from typing import Dict, Any
from gtts import gTTS
import os
import uuid
from .config import DEFAULT_LANGUAGE, AUDIO_OUTPUT_DIR, ensure_dirs
from datetime import datetime


def explain(label: str, context: Dict[str, Any], language: str = DEFAULT_LANGUAGE) -> str:
    """Return simple Hindi/Marathi explanation."""
    if language not in ("hi", "mr"):
        language = "hi"

    if label == "Verified":
        scheme = context.get("scheme", {})
        name = scheme.get("scheme_name", "सरकारी योजना")
        source = scheme.get("source", "")
        if language == "hi":
            msg = (
                f"भाई, यह योजना असली है। '{name}' सरकारी योजना है. "
                f"जाँच के लिए आधिकारिक वेबसाइट देखें: {source}.\n"
                "किसी एजेंट या WhatsApp पर रजिस्ट्रेशन की जरूरत नहीं होती।"
            )
        else:
            msg = (
                f"भाऊ, ही योजना खरी आहे. '{name}' ही सरकारी योजना आहे. "
                f"तपासणीसाठी अधिकृत संकेतस्थळ पाहा: {source}.\n"
                "एजंट किंवा WhatsApp वर नोंदणीची गरज नाही."
            )
        return msg

    if label == "Fake":
        scam = context.get("scam", {})
        explanation = scam.get("explanation", "सरकार WhatsApp पर रजिस्ट्रेशन नहीं करती।")
        if language == "hi":
            return (
                "भाई, यह योजना असली नहीं है।\n"
                f"{explanation}\n"
                "कोई पैसा या कागज मत भेजो।"
            )
        else:
            return (
                "भाऊ, ही योजना खरी नाही.\n"
                "सरकार WhatsApp वर नोंदणी करत नाही आणि कागद/पैसे मागत नाही.\n"
                "कुठलाही पैसा किंवा कागद पाठवू नका."
            )

    # Suspicious
    reason = context.get("reason", "पूरा विवरण नहीं मिला।")
    if language == "hi":
        return (
            "भाई, जानकारी पूरी नहीं है या पक्की नहीं लगती।\n"
            f"कारण: {reason}\n"
            "पहले आधिकारिक वेबसाइट या कृषि विभाग से पुष्टि कर लो।"
        )
    else:
        return (
            "भाऊ, माहिती पूर्ण नाही किंवा खात्रीशीर नाही.\n"
            f"कारण: {reason}\n"
            "आधी अधिकृत संकेतस्थळ किंवा कृषी कार्यालयात पडताळणी करा."
        )


def synthesize_audio(text: str, language: str = DEFAULT_LANGUAGE) -> str:
    ensure_dirs()
    lang_map = {"hi": "hi", "mr": "mr"}
    tts_lang = lang_map.get(language, "hi")
    tts = gTTS(text=text, lang=tts_lang)
    # unique filename per request to avoid caching/path issues
    unique = uuid.uuid4().hex[:8]
    filename = f"kisanmitra_{language}_{unique}.mp3"
    save_path = os.path.join(AUDIO_OUTPUT_DIR, filename)
    tts.save(save_path)
    # return web-friendly relative URL path for the UI
    return f"audio/{filename}"


AUDIO_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'audio'))

def synthesize_audio_fallback(text: str, lang: str, basename: str) -> tuple[str | None, str | None]:
    """Generate speech audio; return (web_relative_path, error_message).
    Tries online gTTS first. If it fails, falls back to offline pyttsx3 (WAV).
    """
    os.makedirs(AUDIO_DIR, exist_ok=True)
    # Primary: gTTS -> mp3
    mp3_filename = f"{basename}_{lang}_{datetime.now().strftime('%H%M%S')}.mp3"
    mp3_path = os.path.join(AUDIO_DIR, mp3_filename)
    try:
        tts = gTTS(text=text, lang=lang)
        tts.save(mp3_path)
        return f"audio/{mp3_filename}", None
    except Exception as e:
        # Fallback: offline TTS using pyttsx3 -> wav
        try:
            import pyttsx3
            engine = pyttsx3.init()
            # Align language voices if possible (best-effort on Windows SAPI5)
            # Note: voice selection may vary per system; keep defaults for reliability.
            wav_filename = f"{basename}_{lang}_{datetime.now().strftime('%H%M%S')}.wav"
            wav_path = os.path.join(AUDIO_DIR, wav_filename)
            engine.save_to_file(text, wav_path)
            engine.runAndWait()
            return f"audio/{wav_filename}", None
        except Exception as e2:
            return None, f"Audio synthesis failed: gTTS error {e}; offline TTS error {e2}"


def synthesize_audio(text: str, language: str = DEFAULT_LANGUAGE) -> str:
    """Backward-compatible wrapper returning web path or raising on failure.
    Uses fallback-enabled synthesize function captured above.
    """
    path, err = synthesize_audio_fallback(text, language, basename="kisanmitra")
    if path:
        return path
    raise Exception(err or "Audio synthesis failed")