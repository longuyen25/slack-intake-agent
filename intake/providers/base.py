from dataclasses import dataclass, field, fields
from datetime import date
from typing import Any, Protocol

from ..catalog import TOPICS, TYPES

MAX_FIELD = 500


class ProviderError(Exception):
    """The reader could not produce a usable reading."""


@dataclass
class Turn:
    text: str
    answers: str | None = None  # the field we had just asked about, if any


@dataclass
class Reading:
    """Facts found in the requester's words. There is deliberately no team or priority here:
    those are worked out in policy.py, so nothing a message says can set them directly."""
    type: str | None = None
    topic: str | None = None
    other_topics: list[str] = field(default_factory=list)
    what: str | None = None
    impact: str | None = None
    who: str | None = None
    needed_by: str | None = None      # the requester's own words, e.g. "by Friday"
    trading_stopped: bool = False     # cafes cannot serve or take payment
    work_blocked: bool = False        # someone cannot do their job, or there is a safety risk
    no_rush: bool = False

    @classmethod
    def from_untrusted(cls, raw: Any) -> "Reading":
        """Keep only known fields with allowed values. Anything else is dropped."""
        if not isinstance(raw, dict):
            raise ProviderError("reading was not an object")
        out = cls()
        for f in fields(cls):
            value = raw.get(f.name)
            if f.name == "type":
                out.type = value if isinstance(value, str) and value in TYPES else None
            elif f.name == "topic":
                out.topic = value if isinstance(value, str) and value in TOPICS else None
            elif f.name == "other_topics":
                items = value if isinstance(value, list) else []
                out.other_topics = [t for t in TOPICS if t in items]
            elif f.name in ("trading_stopped", "work_blocked", "no_rush"):
                setattr(out, f.name, value is True)
            elif isinstance(value, str) and value.strip():
                setattr(out, f.name, value.strip()[:MAX_FIELD])
        out.other_topics = [t for t in out.other_topics if t != out.topic]
        return out


class Provider(Protocol):
    name: str

    def read(self, turns: list[Turn], today: date) -> Reading:
        """Read the whole conversation so far. Raise ProviderError on any failure."""
        ...
