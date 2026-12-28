"""Teams, topics and targets. Edit catalog.json to change routing; no code change needed."""
import json
from pathlib import Path

_data = json.loads((Path(__file__).parent / "catalog.json").read_text())

TEAMS: dict[str, str] = _data["teams"]
TOPICS: dict[str, dict] = _data["topics"]
TYPES: dict[str, dict] = _data["types"]
TARGET_DAYS: dict[str, int] = _data["target_working_days"]
PRIORITIES = list(TARGET_DAYS)

for _key, _topic in TOPICS.items():
    if _topic["team"] not in TEAMS:
        raise ValueError(f"catalog.json: topic '{_key}' points at unknown team '{_topic['team']}'")
