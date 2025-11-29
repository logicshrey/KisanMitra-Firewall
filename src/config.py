import os
from dotenv import load_dotenv

load_dotenv()

MONGODB_URI = os.getenv("MONGODB_URI", "")
DB_NAME = os.getenv("DB_NAME", "kisanmitra")
DEFAULT_LANGUAGE = os.getenv("DEFAULT_LANGUAGE", "hi")  # 'hi' for Hindi, 'mr' for Marathi
AUDIO_OUTPUT_DIR = os.getenv("AUDIO_OUTPUT_DIR", "audio")

# Security and ops
API_KEYS = {k.strip() for k in os.getenv("API_KEYS", "").split(",") if k.strip()}
ADMIN_KEY = os.getenv("ADMIN_KEY", "")
RATE_LIMIT_PER_MINUTE = int(os.getenv("RATE_LIMIT_PER_MINUTE", "60"))


def ensure_dirs():
    os.makedirs(AUDIO_OUTPUT_DIR, exist_ok=True)