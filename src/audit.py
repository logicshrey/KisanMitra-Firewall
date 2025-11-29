import os
import json
from datetime import datetime
from typing import Any, Dict

LOG_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'logs'))
LOG_FILE = os.path.join(LOG_DIR, 'kisanmitra_audit.log')

os.makedirs(LOG_DIR, exist_ok=True)

def log_event(event: Dict[str, Any]) -> None:
    """Append JSON event to audit log with timestamp."""
    payload = {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        **event,
    }
    with open(LOG_FILE, 'a', encoding='utf-8') as f:
        f.write(json.dumps(payload, ensure_ascii=False) + "\n")