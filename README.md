# KisanMitra AI – Rural Agricultural Misinformation Firewall (Local CLI)

KisanMitra detects, verifies, and explains agri-related misinformation targeted at farmers.

This local demo provides a terminal-based chatbot (CLI) that:
- Accepts text messages
- Classifies as Verified / Fake / Suspicious
- Verifies authenticity via MongoDB Atlas
- Explains in simple Hindi/Marathi
- Optionally generates audio using gTTS

## Quick Start

1) Python 3.9+ recommended.

2) Create a `.env` file in the project root with your Atlas URI:
```
MONGODB_URI=mongodb+srv://<user>:<pass>@<cluster-url>/?retryWrites=true&w=majority
DB_NAME=kisanmitra
DEFAULT_LANGUAGE=hi
AUDIO_OUTPUT_DIR=audio
```

3) Install dependencies:
```
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
```

4) Seed MongoDB Atlas with official schemes and known scams:
```
python -m src.tools.seed
```

5) Run the CLI:
```
python -m src.bot_cli --lang hi --audio "PM-KISAN WhatsApp registration link"
```

## What’s Inside

- `src/config.py` – env config, directories
- `src/db.py` – MongoDB connection and collections
- `src/seed_data.py` – seed data for schemes and scams
- `src/verifier.py` – DB lookups + rule-based fake detection
- `src/classifier.py` – prompt wrapper and JSON response
- `src/explainer.py` – Hindi/Marathi explanations + gTTS audio
- `src/bot_cli.py` – CLI entrypoint

## Classifier Prompt
The classifier uses this prompt text and returns:
```
{
  "label": "Verified/Fake/Suspicious",
  "reason": "brief explanation"
}
```
It integrates with the verification agent to produce a consistent output. To plug an LLM, swap `classify_message` implementation to call your model with the included prompt.

## Sample Inputs

- Input: `PM-KISAN WhatsApp registration link`
  - Label: Fake
  - Explanation (hi):
    "भाई, यह योजना असली नहीं है। सरकार WhatsApp पर रजिस्ट्रेशन नहीं करती। कोई पैसा या कागज मत भेजो।"

- Input: `PMFBY फसल बीमा`
  - Label: Verified (after DB seed)
  - Explanation (hi):
    "भाई, यह योजना असली है। 'PMFBY' सरकारी योजना है..."

- Input: `किसान क्रेडिट कार्ड एजेंट से बनता है क्या?`
  - Label: Fake (agent/deposit indicators)

## Notes
- If Atlas connection is unavailable, the system falls back to "Suspicious" unless a rule-based scam indicator is present.
- No deployment is required; local execution is sufficient.
- To extend to Telegram or local web UI, reuse the `pipeline` function in `src/bot_cli.py`.