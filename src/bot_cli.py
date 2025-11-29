import argparse
from typing import Dict

from .db import DB
from .verifier import verify_message
from .classifier import classify_message
from .explainer import explain, synthesize_audio


def pipeline(message: str, language: str, audio: bool, db_uri: str = "") -> Dict:
    db = DB(uri=db_uri) if db_uri else DB()

    # Verification Agent (DB lookup + rules)
    label, ctx = verify_message(message, db)

    # Classifier wrapper with prompt
    cls = classify_message(message, preliminary_label=label, preliminary_reason=ctx.get("reason", ""))

    # Explainability Agent
    explanation = explain(label, ctx, language=language)

    audio_path = None
    if audio:
        try:
            audio_path = synthesize_audio(explanation, language=language)
        except Exception as e:
            audio_path = f"Audio generation failed: {e}"

    return {"classification": cls, "label": label, "context": ctx, "explanation": explanation, "audio": audio_path}


def main():
    parser = argparse.ArgumentParser(description="KisanMitra CLI – rural agri misinformation firewall")
    parser.add_argument("message", nargs="*", help="Message to analyze")
    parser.add_argument("--lang", default="hi", choices=["hi", "mr"], help="Language for explanation: hi (Hindi) or mr (Marathi)")
    parser.add_argument("--audio", action="store_true", help="Generate audio explanation (gTTS)")
    parser.add_argument("--uri", default="", help="MongoDB Atlas connection string (overrides env)")
    args = parser.parse_args()

    if not args.message:
        print("Please provide a message. Example:\npython -m src.bot_cli --lang hi --audio \"PM-KISAN WhatsApp registration link\"")
        return

    input_text = " ".join(args.message)
    result = pipeline(input_text, language=args.lang, audio=args.audio, db_uri=args.uri)

    print("\n=== KisanMitra Result ===")
    print(f"Label: {result['label']}")
    print(f"Reason: {result['classification']['reason']}")
    if result.get("context", {}).get("scheme"):
        s = result["context"]["scheme"]
        print(f"Matched Scheme: {s.get('scheme_name')} | Source: {s.get('source')}")
    if result.get("context", {}).get("scam"):
        sc = result["context"]["scam"]
        print(f"Matched Scam: {sc.get('scam_type')} | Note: {sc.get('explanation')}")

    print("\nExplanation:")
    print(result["explanation"])

    if result.get("audio"):
        print(f"\nAudio: {result['audio']}")


if __name__ == "__main__":
    main()