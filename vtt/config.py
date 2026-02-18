"""Configuration and state file management for VTT.

All persistent state lives under ~/.vtt/:
  config.json   -- user preferences (output_dir, prefix, model, start_number)
  state.json    -- current tracking number counter
  searches.json -- scheduled search configurations
  history.json  -- set of already-transcribed YouTube video IDs
"""

import json
from pathlib import Path

VTT_DIR = Path.home() / ".vtt"

DEFAULTS = {
    "output_dir": str(Path.home() / "Documents"),
    "prefix": "VTT",
    "model": "small",
    "start_number": 10,
    "cookies_from_browser": "",
}


def _ensure_dir():
    VTT_DIR.mkdir(parents=True, exist_ok=True)


def _read_json(path: Path, default=None):
    if default is None:
        default = {}
    if path.exists():
        return json.loads(path.read_text())
    return default


def _write_json(path: Path, data):
    _ensure_dir()
    path.write_text(json.dumps(data, indent=2) + "\n")


# --- Config ---

def get_config() -> dict:
    raw = _read_json(VTT_DIR / "config.json")
    merged = dict(DEFAULTS)
    merged.update(raw)
    return merged


def set_config(key: str, value: str):
    cfg = _read_json(VTT_DIR / "config.json")
    if key in ("start_number",):
        value = int(value)
    cfg[key] = value
    _write_json(VTT_DIR / "config.json", cfg)


# --- State (tracking counter) ---

def get_counter() -> int:
    state = _read_json(VTT_DIR / "state.json")
    if "counter" not in state:
        return get_config()["start_number"]
    return state["counter"]


def increment_counter() -> int:
    """Return the current counter value and advance it by 1."""
    current = get_counter()
    _write_json(VTT_DIR / "state.json", {"counter": current + 1})
    return current


# --- History (transcribed video IDs) ---

def get_history() -> set:
    data = _read_json(VTT_DIR / "history.json", default=[])
    return set(data)


def add_to_history(video_id: str):
    history = get_history()
    history.add(video_id)
    _write_json(VTT_DIR / "history.json", sorted(history))


def is_already_transcribed(video_id: str) -> bool:
    return video_id in get_history()


# --- Searches ---

def get_searches() -> list:
    return _read_json(VTT_DIR / "searches.json", default=[])


def add_search(search_type: str, value: str) -> dict:
    searches = get_searches()
    next_id = max((s["id"] for s in searches), default=0) + 1
    entry = {"id": next_id, "type": search_type, "value": value}
    searches.append(entry)
    _write_json(VTT_DIR / "searches.json", searches)
    return entry


def remove_search(search_id: int) -> bool:
    searches = get_searches()
    filtered = [s for s in searches if s["id"] != search_id]
    if len(filtered) == len(searches):
        return False
    _write_json(VTT_DIR / "searches.json", filtered)
    return True
