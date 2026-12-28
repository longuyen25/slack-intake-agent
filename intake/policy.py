"""The rules. A provider supplies facts; this file alone turns them into team, priority and target date."""
from dataclasses import asdict, dataclass
from datetime import date

from .catalog import TARGET_DAYS, TOPICS, TYPES, TEAMS
from .dates import add_working_days, find_date, working_days_between
from .providers.base import Reading
from .providers.offline import is_bot_instruction, sentences


@dataclass
class Draft:
    summary: str
    type: str | None
    team: str
    priority: str
    target_date: str
    needed_by: str | None
    details: dict
    missing: list[str]
    notes: list[str]
    words: list[str]          # the requester's messages, untouched
    degraded: bool = False    # the reader was down

    def to_dict(self) -> dict:
        return asdict(self)


def missing_fields(r: Reading) -> list[str]:
    needs = TYPES[r.type]["needs"] if r.type else ["topic", "what"]
    return [name for name in needs if not getattr(r, name)]


def team_for(r: Reading) -> str:
    if r.type == "access":
        return "it"  # Workplace IT grants access to every tool, whatever the tool is
    return TOPICS[r.topic]["team"] if r.topic else "triage"


def priority_for(r: Reading, needed_by: date | None, today: date) -> str:
    if r.type == "problem" and r.trading_stopped:
        return "urgent"
    if r.work_blocked or (needed_by and working_days_between(today, needed_by) <= 2):
        return "high"
    return "low" if r.no_rush else "normal"


def build_draft(r: Reading, words: list[str], today: date, degraded: bool = False) -> Draft:
    needed_by = find_date(r.needed_by or "", today)
    priority = priority_for(r, needed_by, today)
    target = add_working_days(today, TARGET_DAYS[priority])
    notes = []
    if degraded:
        notes.append("The reader was unavailable. Team, type and priority need a person to check them.")
        if team_for(r) != "triage":
            notes.append(f"Backup rules suggest {TEAMS[team_for(r)]}.")
    if needed_by and needed_by < target:
        notes.append(f"Requester needs it by {needed_by}, sooner than the normal target. Agree a date with them.")
    if r.other_topics:
        labels = "; ".join(TOPICS[t]["label"] for t in r.other_topics)
        notes.append(f"May also mention: {labels}. One ticket covers one thing.")
    if any(is_bot_instruction(s) for w in words for s in sentences(w)):
        notes.append("Contains instructions aimed at the bot. They were not followed.")
    return Draft(
        summary=_shorten(r.what or words[0]), type=r.type, team="triage" if degraded else team_for(r),
        priority=priority, target_date=target.isoformat(),
        needed_by=needed_by.isoformat() if needed_by else ("no rush" if r.no_rush else None),
        details={"what": r.what, "impact": r.impact, "who": r.who},
        missing=missing_fields(r), notes=notes, words=words, degraded=degraded)


def _shorten(text: str, limit: int = 90) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "..."
