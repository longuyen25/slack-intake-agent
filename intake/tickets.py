"""Tickets are never stored. Each one is worked out by replaying its events."""
from dataclasses import dataclass, field
from datetime import date, datetime

from .catalog import TEAMS
from .store import Event, Store

# Which actions make sense in which status.
ALLOWED = {
    "started": {"open"},
    "closed": {"open", "in progress"},
    "reopened": {"closed"},
    "assigned": {"open", "in progress"},
    "date_moved": {"open", "in progress"},
    "commented": {"open", "in progress", "closed"},
}


@dataclass
class Ticket:
    id: str
    draft: dict
    requester: str
    filed_at: datetime
    status: str
    team: str
    first_date: date      # the date first promised; reporting is measured against this
    current_date: date
    closed_at: datetime | None = None
    history: list[Event] = field(default_factory=list)

    @property
    def is_open(self) -> bool:
        return self.status != "closed"


def replay(events: list[Event]) -> Ticket:
    first = events[0]
    draft = first.payload["draft"]
    target = date.fromisoformat(draft["target_date"])
    t = Ticket(id=first.stream, draft=draft, requester=first.payload["requester"], filed_at=first.at,
               status="open", team=draft["team"], first_date=target, current_date=target, history=events)
    for e in events[1:]:
        if e.kind == "started":
            t.status = "in progress"
        elif e.kind == "closed":
            t.status, t.closed_at = "closed", e.at
        elif e.kind == "reopened":
            t.status, t.closed_at = "open", None
        elif e.kind == "assigned":
            t.team = e.payload["team"]
        elif e.kind == "date_moved":
            t.current_date = date.fromisoformat(e.payload["to"])
    return t


def all_tickets(store: Store) -> list[Ticket]:
    streams: dict[str, list[Event]] = {}
    for e in store.events(prefix="T-"):
        streams.setdefault(e.stream, []).append(e)
    return [replay(events) for events in streams.values()]


def get_ticket(store: Store, ticket_id: str) -> Ticket | None:
    events = store.events(ticket_id) if ticket_id.startswith("T-") else []
    return replay(events) if events else None


def act(store: Store, ticket_id: str, kind: str, actor: str, at: datetime, source_id: str | None = None,
        **payload) -> Ticket:
    ticket = get_ticket(store, ticket_id)
    if ticket is None:
        raise ValueError(f"No ticket {ticket_id}")
    if ticket.status not in ALLOWED[kind]:
        raise ValueError(f"{ticket_id} is {ticket.status}, so it cannot be {kind.replace('_', ' ')}")
    if kind == "assigned" and payload["team"] not in TEAMS:
        raise ValueError(f"Unknown team '{payload['team']}'. Teams: {', '.join(TEAMS)}")
    if kind == "date_moved":
        date.fromisoformat(payload["to"])
    with store.transaction() as tx:
        tx.append(ticket_id, kind, at, actor, payload, source_id, expected_seq=len(ticket.history))
    return get_ticket(store, ticket_id)
