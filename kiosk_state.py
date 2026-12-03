import json
import os
import tempfile
from pathlib import Path
from datetime import datetime, timezone

BASE_DIR = Path(__file__).resolve().parent
STATE_FILE = BASE_DIR / "kiosk_state.json"


def update_state(state, category=None):
    data = {
        "state": state,
        "category": category,
        "updated_at": datetime.now(timezone.utc).isoformat()
    }

    fd, temporary_path = tempfile.mkstemp(
        dir=BASE_DIR,
        suffix=".tmp"
    )

    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(data, file)

        os.replace(temporary_path, STATE_FILE)

    finally:
        if os.path.exists(temporary_path):
            os.remove(temporary_path)


def get_state():
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as file:
            return json.load(file)

    except (OSError, ValueError):
        return {
            "state": "starting",
            "category": None
        }