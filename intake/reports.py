"""Reporting, computed from the same replayed tickets the board shows."""
from dataclasses import dataclass
from datetime import date
from statistics import median

from .catalog import TEAMS
from .store import Store
from .tickets import Ticket


@dataclass
class Row:
    label: str
    open: int
    overdue: int
    closed: int
    median_days: float | None    # calendar days from filed to closed
    on_time: int                 # closed on or before the date FIRST promised
    moved: int                   # tickets whose date was changed at least once

    @property
    def on_time_share(self) -> float | None:
        return self.on_time / self.closed if self.closed else None


def is_overdue(t: Ticket, today: date) -> bool:
    return t.is_open and t.current_date < today


def days_to_close(t: Ticket) -> float:
    return (t.closed_at - t.filed_at).total_seconds() / 86400


def days_late(t: Ticket) -> int:
    """Calendar days between the first promise and the actual close. Negative means early."""
    return (t.closed_at.date() - t.first_date).days


def summarise(label: str, tickets: list[Ticket], today: date) -> Row:
    closed = [t for t in tickets if not t.is_open]
    return Row(label=label, open=len(tickets) - len(closed), overdue=sum(is_overdue(t, today) for t in tickets),
               closed=len(closed), median_days=median(map(days_to_close, closed)) if closed else None,
               on_time=sum(days_late(t) <= 0 for t in closed),
               moved=sum(any(e.kind == "date_moved" for e in t.history) for t in tickets))


def by_team(tickets: list[Ticket], today: date) -> list[Row]:
    return [summarise(name, mine, today) for key, name in TEAMS.items()
            if (mine := [t for t in tickets if t.team == key])]


def never_confirmed(store: Store) -> int:
    """Conversations that started but were neither filed nor cancelled."""
    last = {e.stream: e.payload["stage"] for e in store.events(prefix="conv:")}
    return sum(stage in ("asking", "confirming") for stage in last.values())
