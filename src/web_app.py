from flask import Flask, render_template_string, request, send_from_directory, jsonify, Response
from typing import Optional
import os
import time
import io
import json
import urllib.parse
import urllib.request

# Optional OCR/Image libraries
try:
    from PIL import Image, ImageChops, ImageStat
    PIL_AVAILABLE = True
except Exception:
    PIL_AVAILABLE = False

from .bot_cli import pipeline
from .classifier import classify_message
from .explainer import explain, synthesize_audio
from .config import AUDIO_OUTPUT_DIR, API_KEYS, ADMIN_KEY, RATE_LIMIT_PER_MINUTE, ensure_dirs
from .audit import log_event

app = Flask(__name__)

REQUESTS_TOTAL = 0
AUDIO_SUCCESS_TOTAL = 0
AUDIO_FAILURE_TOTAL = 0
VIDEO_ANALYZE_TOTAL = 0
IMAGE_ANALYZE_TOTAL = 0
_RATE_BUCKET: dict[tuple[str, int], int] = {}


def _minute_bucket() -> int:
    return int(time.time() // 60)


def _client_ip() -> str:
    fwd = (request.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
    return fwd or (request.remote_addr or "unknown")


def _rate_limited() -> bool:
    minute = _minute_bucket()
    ip = _client_ip()
    key = (ip, minute)
    count = _RATE_BUCKET.get(key, 0)
    if count >= RATE_LIMIT_PER_MINUTE:
        return True
    _RATE_BUCKET[key] = count + 1
    # light cleanup of old buckets
    if len(_RATE_BUCKET) > 1000:
        for (i, m) in list(_RATE_BUCKET.keys()):
            if m < minute - 2:
                _RATE_BUCKET.pop((i, m), None)
    return False


def _require_api_key() -> bool:
    if not API_KEYS:
        return True
    api_key = request.headers.get("X-API-Key", "")
    return api_key in API_KEYS


# --- Heuristics for YouTube analysis ---
SUSPICIOUS_WORDS = [
    "giveaway", "free", "payment", "processing", "token", "fee", "deposit",
    "agent", "whatsapp", "register", "aadhaar", "otp", "upi", "qr", "advance",
    "scheme", "pm-kisan", "pmkisan", "govt", "government", "credit card", "kcc",
]
YOUTUBE_HOSTS = {"www.youtube.com", "youtube.com", "youtu.be", "m.youtube.com"}


def _youtube_oembed(url: str) -> Optional[dict]:
    try:
        q = urllib.parse.quote(url, safe="")
        oembed_url = f"https://www.youtube.com/oembed?url={q}&format=json"
        with urllib.request.urlopen(oembed_url, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data
    except Exception:
        return None


def analyze_youtube(url: str) -> dict:
    parsed = urllib.parse.urlparse(url)
    host_ok = parsed.netloc.lower() in YOUTUBE_HOSTS
    ctx = {"input_url": url, "host": parsed.netloc}

    if not host_ok:
        return {
            "label": "Suspicious",
            "explanation": "URL host is not a recognized YouTube domain.",
            "score": 80,
            "context": ctx,
        }

    # Extract video id
    video_id = None
    if parsed.netloc.lower() == "youtu.be":
        video_id = parsed.path.lstrip("/") or None
    else:
        qs = urllib.parse.parse_qs(parsed.query)
        video_id = (qs.get("v") or [None])[0]

    data = _youtube_oembed(url)
    title = data.get("title") if data else None
    author = data.get("author_name") if data else None
    ctx.update({"video_id": video_id, "title": title, "author": author})

    score = 0
    reasons = []
    low_title = (title or "").lower()
    for w in SUSPICIOUS_WORDS:
        if w in low_title:
            score += 15
            reasons.append(f"Title contains suspicious term: {w}")
    if author and any(x in author.lower() for x in ["pm-kisan", "pmkisan", "kisan", "govt", "government", "official"]):
        reasons.append("Author name implies official affiliation – verify channel authenticity")
        score += 5
    if not data:
        reasons.append("Could not fetch oEmbed metadata; limited analysis")
        score += 10
    if not video_id:
        reasons.append("Missing video id in URL")
        score += 20

    # Map score to label
    if score >= 50:
        label = "Fake"
    elif score >= 20:
        label = "Suspicious"
    else:
        label = "Verified"

    explanation = "; ".join(reasons) or "No obvious risk indicators found in title/metadata."
    return {"label": label, "explanation": explanation, "score": score, "context": ctx}


# --- Image analysis (OCR + ELA) ---
try:
    import pytesseract  # optional, requires system tesseract
    OCR_AVAILABLE = True
except Exception:
    OCR_AVAILABLE = False


def _error_level_analysis(img, quality: int = 90) -> float:
    if not PIL_AVAILABLE:
        return 0.0
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=quality)
    buf.seek(0)
    resaved = Image.open(buf)
    ela = ImageChops.difference(img.convert("RGB"), resaved.convert("RGB"))
    stat = ImageStat.Stat(ela)
    return sum(stat.mean) / len(stat.mean)


def _extract_text(img) -> Optional[str]:
    if OCR_AVAILABLE:
        try:
            return pytesseract.image_to_string(img)
        except Exception:
            return None
    return None


def analyze_image_storage(file_storage) -> dict:
    if not file_storage:
        return {"label": "Error", "explanation": "No image uploaded.", "context": {}}
    try:
        if not PIL_AVAILABLE:
            raise RuntimeError("Pillow not available for image processing.")
        img = Image.open(file_storage.stream)
    except Exception as e:
        return {"label": "Error", "explanation": f"Cannot read image: {e}", "context": {}}

    ela_score = _error_level_analysis(img)
    ocr_text = _extract_text(img)

    manipulation_suspected = ela_score >= 20.0  # heuristic threshold; tune with dataset
    reasons = []
    if manipulation_suspected:
        reasons.append(f"ELA score high ({ela_score:.1f}); possible manipulation")
    else:
        reasons.append(f"ELA score normal ({ela_score:.1f})")
    if ocr_text:
        reasons.append("OCR extracted text for content analysis")
        label, ctx = classify_message(ocr_text)
        exp = explain(label, ctx, "hi")
        news_context = {"ocr_text": ocr_text[:500]}
        return {
            "label": label,
            "explanation": exp,
            "context": {**news_context, "manipulation_suspected": manipulation_suspected, "ela_score": ela_score},
        }

    return {
        "label": "Suspicious" if manipulation_suspected else "Verified",
        "explanation": "; ".join(reasons),
        "context": {"manipulation_suspected": manipulation_suspected, "ela_score": ela_score},
    }


PAGE = """
<!doctype html>
<html lang=\"en\" class=\"h-full\">
<head>
  <meta charset=\"utf-8\">
  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">
  <title>KisanMitra – Rural Agri Intelligence Firewall</title>
  <script src=\"https://cdn.tailwindcss.com\"></script>
  <script>tailwind.config = { darkMode: 'class' }</script>
</head>
<body class=\"h-full bg-slate-50 text-slate-900 dark:bg-slate-900 dark:text-slate-100\">
  <div class=\"min-h-full\">
    <header class=\"border-b border-slate-200 dark:border-slate-800 bg-white/70 backdrop-blur dark:bg-slate-900/70\">
      <div class=\"max-w-6xl mx-auto px-4 py-3 flex items-center justify-between\">
        <div class=\"flex items-center gap-2\">
          <span class=\"text-2xl\">🚜</span>
          <span class=\"font-semibold text-lg\">KisanMitra</span>
          <span class=\"ml-2 text-xs px-2 py-0.5 rounded-full bg-sky-100 text-sky-700 dark:bg-sky-900/40 dark:text-sky-300\">Rural Agri Intelligence Firewall</span>
        </div>
        <div class=\"flex items-center gap-2\">
          <span id=\"healthBadge\" class=\"text-xs px-2 py-0.5 rounded-full bg-lime-100 text-lime-700 dark:bg-lime-900/40 dark:text-lime-300\">checking…</span>
          <button id=\"darkToggle\" class=\"text-sm px-3 py-1 rounded border border-slate-300 dark:border-slate-700\">🌗 Theme</button>
        </div>
      </div>
    </header>

    <main class=\"max-w-6xl mx-auto px-4 py-8\">
      <section class=\"relative overflow-hidden rounded-2xl p-6 md:p-10 bg-gradient-to-tr from-slate-800 via-slate-700 to-sky-700 text-white shadow\">
        <div class=\"max-w-3xl\">
          <h1 class=\"text-3xl md:text-4xl font-bold\">Government-grade misinformation protection for rural agriculture</h1>
          <p class=\"mt-4 text-slate-200\">Analyze schemes, products, claims, YouTube videos, and news images. See verified matches from official sources, flag scams, and produce explanations with audio — even offline.</p>
          <div class=\"mt-4 flex gap-2\">
            <span class=\"text-xs px-2 py-0.5 rounded-full bg-slate-900/40 border border-slate-600\">Offline TTS</span>
            <span class=\"text-xs px-2 py-0.5 rounded-full bg-slate-900/40 border border-slate-600\">Audit Logs</span>
            <span class=\"text-xs px-2 py-0.5 rounded-full bg-slate-900/40 border border-slate-600\">API + Health</span>
            <span class=\"text-xs px-2 py-0.5 rounded-full bg-slate-900/40 border border-slate-600\">Video & Image Analysis</span>
          </div>
        </div>
      </section>

      <div class=\"grid grid-cols-1 md:grid-cols-2 gap-6 mt-8\">
        <section class=\"rounded-xl border border-slate-200 dark:border-slate-800 bg-white/70 dark:bg-slate-900/60 backdrop-blur p-4 md:p-6\">
          <h2 class=\"text-lg font-semibold\">Analyze a message</h2>
          <p class=\"text-sm text-slate-500 dark:text-slate-400\">Verified = official scheme. Fake = known scam indicators. Suspicious = insufficient info.</p>
          <form method=\"post\" id=\"kmForm\" class=\"mt-3 space-y-3\">
            <label class=\"block text-sm font-medium\">Message (योजना/स्कीम/प्रोडक्ट):</label>
            <textarea id=\"message\" name=\"message\" placeholder=\"उदाहरण: PM-KISAN WhatsApp registration link\" class=\"w-full h-36 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 p-3\">{{message or ''}}</textarea>
            <div class=\"flex flex-wrap items-center gap-3\">
              <label class=\"text-sm\">Language:
                <select name=\"lang\" class=\"ml-1 rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-1\">
                  <option value=\"hi\" {% if lang=='hi' %}selected{% endif %}>Hindi</option>
                  <option value=\"mr\" {% if lang=='mr' %}selected{% endif %}>Marathi</option>
                </select>
              </label>
              <label class=\"text-sm\">
                <input type=\"checkbox\" name=\"audio\" {% if audio %}checked{% endif %}/> Audio
              </label>
              <button type=\"submit\" id=\"submitBtn\" class=\"px-4 py-2 rounded bg-sky-500 hover:bg-sky-600 text-white\">Analyze</button>
              <button type=\"button\" id=\"speakBtn\" class=\"px-4 py-2 rounded border border-slate-300 dark:border-slate-700\">🎤 Speak</button>
            </div>
            <div class=\"flex flex-wrap gap-2 mt-1\">
              <span class=\"text-xs px-3 py-1 rounded-full border border-slate-300 dark:border-slate-700 cursor-pointer\" data-text=\"PMFBY फसल बीमा जानकारी चाहिए\">PMFBY</span>
              <span class=\"text-xs px-3 py-1 rounded-full border border-slate-300 dark:border-slate-700 cursor-pointer\" data-text=\"PM-KISAN WhatsApp registration link भेजो\">Fake PM-KISAN</span>
              <span class=\"text-xs px-3 py-1 rounded-full border border-slate-300 dark:border-slate-700 cursor-pointer\" data-text=\"KCC किसान क्रेडिट कार्ड का ब्याज कितना है\">KCC</span>
              <span class=\"text-xs px-3 py-1 rounded-full border border-slate-300 dark:border-slate-700 cursor-pointer\" data-text=\"PM-KISAN WhatsApp नोंदणी लिंक\">Marathi Fake</span>
            </div>
            <p class=\"text-xs text-slate-500 dark:text-slate-400\">Scam signals: WhatsApp registration, processing/token fee, deposit, agent, Aadhaar/OTP, fake portal/app, UPI/QR advance payment.</p>
          </form>

          {% if result %}
          <div class=\"mt-4 rounded-lg border border-slate-200 dark:border-slate-800 p-4\">
            <div class=\"text-sm\"><span class=\"px-2 py-0.5 text-xs rounded-full border border-slate-300 dark:border-slate-700\">Label</span> <strong class=\"ml-2\">{{result.label}}</strong></div>
            <div class=\"text-sm mt-1\">Reason: {{result.classification.reason or '—'}}\"</div>
            {% if result.context.scheme %}
              <div class=\"text-sm mt-1\">✅ Matched Scheme: <strong>{{result.context.scheme.scheme_name}}</strong> | <a href=\"{{result.context.scheme.source}}\" target=\"_blank\" class=\"text-sky-600 dark:text-sky-300\">Source</a></div>
            {% endif %}
            {% if result.context.scam %}
              <div class=\"text-sm mt-1\">⚠️ Matched Scam: <strong>{{result.context.scam.scam_type}}</strong> | {{result.context.scam.explanation}}</div>
            {% endif %}
            <hr class=\"my-3 border-slate-200 dark:border-slate-800\"/>
            <div class=\"text-sm\"><strong>Explanation:</strong><br/>{{result.explanation}}</div>
            <div class=\"flex gap-2 mt-2\">
              <button type=\"button\" id=\"copyBtn\" class=\"px-3 py-1 rounded border border-slate-300 dark:border-slate-700\">📋 Copy</button>
            </div>
            {% if result.audio and result.audio[:6] == 'audio/' %}
              <div class=\"mt-2 text-sm\">🔊 Audio: <a href=\"/{{result.audio}}\" target=\"_blank\" class=\"text-sky-600 dark:text-sky-300\">/{{result.audio}}</a></div>
              <audio controls src=\"/{{result.audio}}\" class=\"w-full mt-1\"></audio>
            {% elif result.audio %}
              <div class=\"text-xs text-slate-500 mt-1\">Audio error: {{result.audio}}</div>
            {% endif %}
          </div>
          {% endif %}
        </section>

        <section class=\"rounded-xl border border-slate-200 dark:border-slate-800 bg-white/70 dark:bg-slate-900/60 backdrop-blur p-4 md:p-6\">
          <h2 class=\"text-lg font-semibold\">YouTube video analysis</h2>
          <form method=\"post\" action=\"/analyze_video\" class=\"mt-3 space-y-3\">
            <input type=\"url\" name=\"video_url\" placeholder=\"Paste YouTube URL\" class=\"w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 p-3\"/>
            <button type=\"submit\" class=\"px-4 py-2 rounded bg-sky-500 hover:bg-sky-600 text-white\">Analyze Video</button>
          </form>
          {% if video_result %}
          <div class=\"mt-4 rounded-lg border border-slate-200 dark:border-slate-800 p-4\">
            <div class=\"text-sm\">Label: <strong>{{video_result.label}}</strong> • Score: {{video_result.score}}</div>
            <div class=\"text-sm mt-1\">Explanation: {{video_result.explanation}}</div>
            <div class=\"text-xs mt-1\">Author: {{video_result.context.author or '—'}} • Title: {{video_result.context.title or '—'}} • Video ID: {{video_result.context.video_id or '—'}}</div>
          </div>
          {% endif %}
        </section>
      </div>

      <div class=\"grid grid-cols-1 md:grid-cols-2 gap-6 mt-6\">
        <section class=\"rounded-xl border border-slate-200 dark:border-slate-800 bg-white/70 dark:bg-slate-900/60 backdrop-blur p-4 md:p-6\">
          <h2 class=\"text-lg font-semibold\">News/Image analysis</h2>
          <form method=\"post\" action=\"/analyze_image\" enctype=\"multipart/form-data\" class=\"mt-3 space-y-3\">
            <input type=\"file\" name=\"image\" accept=\"image/*\" class=\"w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 p-3\"/>
            <button type=\"submit\" class=\"px-4 py-2 rounded bg-sky-500 hover:bg-sky-600 text-white\">Analyze Image</button>
          </form>
          {% if image_result %}
          <div class=\"mt-4 rounded-lg border border-slate-200 dark:border-slate-800 p-4\">
            <div class=\"text-sm\">Label: <strong>{{image_result.label}}</strong></div>
            <div class=\"text-sm mt-1\">Explanation: {{image_result.explanation}}</div>
            <div class=\"text-xs mt-1\">ELA: {{image_result.context.ela_score if image_result.context and image_result.context.ela_score is not none else '—'}} • Manipulation suspected: {{image_result.context.manipulation_suspected if image_result.context else '—'}}</div>
            {% if image_result.context.ocr_text %}
              <div class=\"text-xs mt-1\"><strong>OCR preview:</strong> {{image_result.context.ocr_text}}</div>
            {% endif %}
          </div>
          {% endif %}
        </section>

        <section class=\"rounded-xl border border-slate-200 dark:border-slate-800 bg-white/70 dark:bg-slate-900/60 backdrop-blur p-4 md:p-6\">
          <h2 class=\"text-lg font-semibold\">Operations</h2>
          <div class=\"grid grid-cols-2 gap-3 text-sm mt-2\">
            <div class=\"rounded-lg border border-slate-200 dark:border-slate-800 p-3\">
              <div class=\"font-medium\">Health</div>
              <div id=\"healthText\" class=\"text-slate-600 dark:text-slate-400\">Loading…</div>
              <a href=\"/health\" target=\"_blank\" class=\"text-xs text-sky-600 dark:text-sky-300\">/health</a>
            </div>
            <div class=\"rounded-lg border border-slate-200 dark:border-slate-800 p-3\">
              <div class=\"font-medium\">API</div>
              <div class=\"text-slate-600 dark:text-slate-400\">POST /api/analyze</div>
              <div class=\"text-slate-600 dark:text-slate-400\">POST /api/analyze_video</div>
              <div class=\"text-slate-600 dark:text-slate-400\">POST /api/analyze_image</div>
            </div>
          </div>
          <div class=\"mt-3 text-xs text-slate-500 dark:text-slate-400\">Admin page and metrics available for ops teams.</div>
        </section>
      </div>
    </main>

    <footer class=\"mt-10 border-t border-slate-200 dark:border-slate-800 py-6 text-center text-xs text-slate-500 dark:text-slate-400\">
      <div class=\"max-w-6xl mx-auto px-4\">
        <a href=\"/admin\" class=\"text-sky-600 dark:text-sky-300\">Admin</a> • <a href=\"/metrics\" class=\"text-sky-600 dark:text-sky-300\">Metrics</a> • <a href=\"/health\" class=\"text-sky-600 dark:text-sky-300\">Health</a>
      </div>
    </footer>
  </div>

  <script>
    const form = document.getElementById('kmForm');
    const btn = document.getElementById('submitBtn');
    const speakBtn = document.getElementById('speakBtn');
    const copyBtn = document.getElementById('copyBtn');
    const darkToggle = document.getElementById('darkToggle');
    const healthBadge = document.getElementById('healthBadge');
    const healthText = document.getElementById('healthText');

    form?.addEventListener('submit', () => { btn.disabled = true; btn.textContent = 'Analyzing…'; });

    document.querySelectorAll('[data-text]').forEach(el => {
      el.addEventListener('click', () => { const t = el.getAttribute('data-text') || ''; document.getElementById('message').value = t; });
    });

    copyBtn?.addEventListener('click', () => {
      const explEl = Array.from(document.querySelectorAll('.result, .mt-4'))[0];
      if (!explEl) return; const text = explEl.innerText || '';
      navigator.clipboard?.writeText(text);
      copyBtn.textContent = '✅ Copied'; setTimeout(() => copyBtn.textContent = '📋 Copy', 1500);
    });

    darkToggle?.addEventListener('click', () => { document.documentElement.classList.toggle('dark'); });

    speakBtn?.addEventListener('click', async () => {
      const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (!SR) { alert('Speech recognition not supported in this browser.'); return; }
      const r = new SR(); r.lang = 'hi-IN'; r.continuous = false; r.interimResults = false;
      r.onresult = (e) => { const text = e.results[0][0].transcript; document.getElementById('message').value = text; };
      r.onerror = (e) => { console.error('Speech error', e); }; r.start();
    });

    async function fetchHealth() {
      try {
        const res = await fetch('/health'); const json = await res.json();
        const ok = json.status === 'ok';
        healthBadge.textContent = ok ? 'healthy' : json.status;
        healthBadge.className = ok ? 'text-xs px-2 py-0.5 rounded-full bg-lime-100 text-lime-700 dark:bg-lime-900/40 dark:text-lime-300' : 'text-xs px-2 py-0.5 rounded-full bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300';
        healthText.textContent = JSON.stringify(json);
      } catch (e) { healthBadge.textContent = 'error'; healthText.textContent = String(e); }
    }
    fetchHealth();
  </script>
</body>
</html>
"""


@app.route("/", methods=["GET", "POST"])
def index():
    result: Optional[dict] = None
    message = ""
    lang = "hi"
    audio = False

    if request.method == "POST":
        message = request.form.get("message", "").strip()
        lang = request.form.get("lang", "hi")
        audio = request.form.get("audio") is not None
        if message:
            try:
                result = pipeline(message, language=lang, audio=audio)
            except Exception as e:
                result = {"label": "Error", "classification": {"reason": str(e)}, "context": {}, "explanation": ""}
    return render_template_string(PAGE, result=result, message=message, lang=lang, audio=audio)


@app.route("/audio/<path:filename>")
def audio(filename):
    base = os.path.abspath(AUDIO_OUTPUT_DIR)
    path = os.path.join(base, filename)
    if not os.path.exists(path):
        return "Audio file not found", 404
    return send_from_directory(base, filename)


@app.route('/analyze_video', methods=['POST'])
def analyze_video_form():
    url = (request.form.get('video_url') or '').strip()
    res = analyze_youtube(url)
    try:
        log_event({"route": "/analyze_video", **res, "ip": _client_ip(), "input_url": url})
    except Exception:
        pass
    return render_template_string(PAGE, video_result=res)


@app.route('/analyze_image', methods=['POST'])
def analyze_image_form():
    file = request.files.get('image')
    res = analyze_image_storage(file)
    try:
        log_event({"route": "/analyze_image", **res, "ip": _client_ip()})
    except Exception:
        pass
    return render_template_string(PAGE, image_result=res)


@app.route('/api/analyze', methods=['POST'])
def api_analyze():
    global REQUESTS_TOTAL, AUDIO_SUCCESS_TOTAL, AUDIO_FAILURE_TOTAL

    if _rate_limited():
        resp = {"error": "rate_limited", "limit_per_minute": RATE_LIMIT_PER_MINUTE}
        try: log_event({"route": "/api/analyze", **resp, "ip": _client_ip()})
        except Exception: pass
        return jsonify(resp), 429

    if not _require_api_key():
        resp = {"error": "unauthorized", "message": "Missing or invalid X-API-Key"}
        try: log_event({"route": "/api/analyze", **resp, "ip": _client_ip()})
        except Exception: pass
        return jsonify(resp), 401

    REQUESTS_TOTAL += 1

    data = request.get_json(force=True, silent=True) or {}
    message = (data.get('message') or '').strip()
    language = data.get('language') or 'hi'
    want_audio = bool(data.get('audio'))

    label, context = classify_message(message)
    explanation = explain(label, context, language)

    audio_web_path = None
    audio_error = None
    if want_audio and explanation:
        try:
            audio_web_path = synthesize_audio(explanation, language)
            AUDIO_SUCCESS_TOTAL += 1
        except Exception as e:
            audio_error = str(e)
            AUDIO_FAILURE_TOTAL += 1

    resp = {
        "label": label,
        "explanation": explanation,
        "language": language,
        "audio_path": audio_web_path,
        "audio_error": audio_error,
    }
    try:
        log_event({"route": "/api/analyze", **resp, "message": message, "audio": want_audio, "ip": _client_ip()})
    except Exception:
        pass
    return jsonify(resp)


@app.route('/api/analyze_video', methods=['POST'])
def api_analyze_video():
    global VIDEO_ANALYZE_TOTAL
    if _rate_limited():
        return jsonify({"error": "rate_limited", "limit_per_minute": RATE_LIMIT_PER_MINUTE}), 429
    if not _require_api_key():
        return jsonify({"error": "unauthorized", "message": "Missing or invalid X-API-Key"}), 401
    data = request.get_json(force=True, silent=True) or {}
    url = (data.get('url') or '').strip()
    res = analyze_youtube(url)
    VIDEO_ANALYZE_TOTAL += 1
    try:
        log_event({"route": "/api/analyze_video", **res, "ip": _client_ip(), "input_url": url})
    except Exception:
        pass
    return jsonify(res)


@app.route('/api/analyze_image', methods=['POST'])
def api_analyze_image():
    global IMAGE_ANALYZE_TOTAL
    if _rate_limited():
        return jsonify({"error": "rate_limited", "limit_per_minute": RATE_LIMIT_PER_MINUTE}), 429
    if not _require_api_key():
        return jsonify({"error": "unauthorized", "message": "Missing or invalid X-API-Key"}), 401
    file = request.files.get('image')
    res = analyze_image_storage(file)
    IMAGE_ANALYZE_TOTAL += 1
    try:
        log_event({"route": "/api/analyze_image", **res, "ip": _client_ip()})
    except Exception:
        pass
    return jsonify(res)


@app.route('/health', methods=['GET'])
def health():
    try:
        ensure_dirs()
        audio_abs = os.path.abspath(AUDIO_OUTPUT_DIR)
        ok = os.path.isdir(audio_abs)
        status = {"status": "ok" if ok else "degraded", "audio_dir": ok, "ocr_available": OCR_AVAILABLE, "pil_available": PIL_AVAILABLE}
    except Exception as e:
        status = {"status": "error", "error": str(e)}
    try:
        log_event({"route": "/health", **status, "ip": _client_ip()})
    except Exception:
        pass
    return jsonify(status)


@app.route('/metrics', methods=['GET'])
def metrics():
    lines = [
        f"km_requests_total {REQUESTS_TOTAL}",
        f"km_audio_success_total {AUDIO_SUCCESS_TOTAL}",
        f"km_audio_failure_total {AUDIO_FAILURE_TOTAL}",
        f"km_video_analyze_total {VIDEO_ANALYZE_TOTAL}",
        f"km_image_analyze_total {IMAGE_ANALYZE_TOTAL}",
    ]
    body = "\n".join(lines) + "\n"
    return Response(body, mimetype='text/plain')


@app.route('/admin')
def admin():
    if ADMIN_KEY:
        key = request.headers.get('X-Admin-Key') or request.args.get('key') or ''
        if key != ADMIN_KEY:
            return "Unauthorized", 401
    log_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'logs', 'kisanmitra_audit.log'))
    logs = []
    try:
        if os.path.exists(log_path):
            with open(log_path, 'r', encoding='utf-8') as f:
                lines = f.readlines()[-200:]
                logs = [l.strip() for l in lines if l.strip()]
    except Exception as e:
        logs = [f"Error reading logs: {e}"]

    ADMIN_PAGE = """
    <!doctype html>
    <html lang=\"en\">
    <head>
      <meta charset=\"utf-8\">
      <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">
      <title>Admin – KisanMitra</title>
      <script src=\"https://cdn.tailwindcss.com\"></script>
    </head>
    <body class=\"bg-slate-50 text-slate-900\">
      <div class=\"max-w-5xl mx-auto px-4 py-6\">
        <h1 class=\"text-2xl font-semibold\">Admin – Audit Logs</h1>
        <p class=\"text-sm text-slate-600\">Showing latest entries from kisanmitra_audit.log</p>
        <div class=\"mt-4 rounded border border-slate-200 bg-white\">
          <pre class=\"p-3 text-xs overflow-auto max-h-[70vh]\">{{ logs_text }}</pre>
        </div>
      </div>
    </body>
    </html>
    """
    return render_template_string(ADMIN_PAGE, logs_text="\n".join(logs))


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)