"""The conversation. Knows nothing about Slack."""
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from . import tickets
from .catalog import TARGET_DAYS, TEAMS, TOPICS, TYPES
from .dates import add_working_days
from .policy import Draft, build_draft
from .providers.base import Provider, Reading, Turn
from .providers.offline import OfflineProvider
from .store import Conflict, Duplicate, Store

log = logging.getLogger(__name__)

MAX_QUESTIONS = 3
MAX_TURNS = 10       # after this the model is not called again for the conversation
MAX_CHARS = 4000
YES = {"yes", "y", "yep", "yeah", "yes please", "ok", "okay", "confirm", "file it", "looks good", "correct"}
CANCEL = {"cancel", "never mind", "nevermind", "forget it", "stop"}
FIELD_LABELS = {"topic": "What it is about", "what": "What is needed", "impact": "Who it affects or what it is for",
                "who": "Who needs access", "needed_by": "When it is needed"}


@dataclass
class Message:
    conversation: str
    source_id: str      # the same message delivered twice must carry the same id
    user: str
    text: str
    user_name: str | None = None


@dataclass
class Reply:
    kind: str           # question, draft, filed, cancelled, comment, help, duplicate, ignored
    text: str = ""
    ticket: str | None = None


def question_for(name: str, kind: str | None) -> str:
    if name == "topic":
        return "What is this about? For example: " + "; ".join(t["label"] for t in TOPICS.values()) + "."
    if name == "impact":
        return ("What is it for, and who will use it?" if kind == "request"
                else "Who is affected, and what can't they do because of it?")
    return {"what": "What exactly is happening, or what do you need?",
            "who": "Who needs the access?",
            "needed_by": "When do you need it by? \"No rush\" is a fine answer."}[name]


def show_draft(d: Draft) -> str:
    kind = TYPES[d.type]["label"] if d.type else "Not clear yet"
    lines = ["Here is what I will file:", f"  Summary: {d.summary}", f"  Type: {kind}", f"  Team: {TEAMS[d.team]}",
             f"  Priority: {d.priority} (target {d.target_date})"]
    if d.missing:
        lines.append("  Still unknown: " + ", ".join(FIELD_LABELS[m].lower() for m in d.missing))
    lines += [f"  Note: {n}" for n in d.notes]
    lines.append("Reply \"yes\" to file it, \"cancel\" to drop it, or tell me what to change.")
    return "\n".join(lines)


class Engine:
    def __init__(self, store: Store, provider: Provider, now: Callable[[], datetime] | None = None):
        self.store, self.provider = store, provider
        self.now = now or (lambda: datetime.now(timezone.utc))
        self.backup = OfflineProvider()

    def knows(self, conversation: str) -> bool:
        return bool(self.store.events(f"conv:{conversation}"))

    def handle(self, m: Message) -> Reply:
        m.text = m.text.strip()[:MAX_CHARS]
        if not m.text:
            return Reply("help", "Tell me what you need in your own words, and I will turn it into a ticket.")
        for _ in range(3):
            if self.store.seen(m.source_id):
                return Reply("duplicate")
            try:
                return self._handle(m)
            except Duplicate:
                return Reply("duplicate")
            except Conflict:
                continue  # another message in this conversation got in first; start again from its result
        raise Conflict(m.conversation)

    def _handle(self, m: Message) -> Reply:
        stream = f"conv:{m.conversation}"
        events = self.store.events(stream)
        state = dict(events[-1].payload) if events else {}
        if not state or state["stage"] == "cancelled":
            state = {"stage": "asking", "requester": m.user, "name": m.user_name or m.user,
                     "turns": [], "asked": [], "pending": None}

        if state["stage"] == "filed":
            tickets.act(self.store, state["ticket"], "commented", m.user_name or m.user, self.now(),
                        source_id=m.source_id, text=m.text)
            return Reply("comment", f"Added to {state['ticket']}.", state["ticket"])
        if m.user != state["requester"]:
            return Reply("ignored")  # only the person asking can answer for, confirm or cancel their request

        said = re.sub(r"[^a-z ]", "", m.text.lower()).strip()
        if said in CANCEL:
            state["stage"] = "cancelled"
            reply = Reply("cancelled", "Dropped. Nothing was filed.")
        elif state["stage"] == "confirming" and said in YES:
            return self._file(m, stream, state, len(events))
        elif state["stage"] == "confirming" and said in {"no", "nope"}:
            reply = Reply("draft", "What should I change? Or say \"cancel\" to drop it.")
        else:
            reply = self._read(m, state)

        with self.store.transaction() as tx:
            tx.append(stream, "message", self.now(), m.user, {**state, "text": m.text, "reply": reply.text},
                      m.source_id, expected_seq=len(events))
        return reply

    def _read(self, m: Message, state: dict) -> Reply:
        state["turns"] = state["turns"] + [{"text": m.text, "answers": state["pending"]}]
        words = [t["text"] for t in state["turns"]]
        today = self.now().date()
        if len(state["turns"]) > MAX_TURNS:
            state["draft"] = {**state["draft"], "words": words}
            return Reply("draft", "I have added that to the request as written.\n" + show_draft(Draft(**state["draft"])))

        turns, degraded = [Turn(**t) for t in state["turns"]], False
        try:
            reading = self.provider.read(turns, today)
        except Exception as error:  # any failure of the reader must still end in a ticket
            log.warning("Reader '%s' failed: %s", self.provider.name, type(error).__name__)
            reading, degraded = self._backup_reading(turns, today), True

        draft = build_draft(reading, words, today, degraded)
        state["draft"], state["pending"] = draft.to_dict(), None
        to_ask = [f for f in draft.missing if f not in state["asked"]]
        if to_ask and not degraded and len(state["asked"]) < MAX_QUESTIONS:
            state["stage"], state["pending"] = "asking", to_ask[0]
            state["asked"] = state["asked"] + [to_ask[0]]
            return Reply("question", question_for(to_ask[0], draft.type))
        state["stage"] = "confirming"
        return Reply("draft", show_draft(draft))

    def _backup_reading(self, turns: list[Turn], today) -> Reading:
        try:
            return self.backup.read(turns, today)
        except Exception:
            log.exception("Backup rules failed too")
            return Reading()

    def _file(self, m: Message, stream: str, state: dict, seq: int) -> Reply:
        d = state["draft"]  # the clock starts when the ticket is filed, not when it was drafted
        d["target_date"] = add_working_days(self.now().date(), TARGET_DAYS[d["priority"]]).isoformat()
        with self.store.transaction() as tx:  # the confirmation and the ticket are saved together
            ticket = tx.next_ticket_id()
            state |= {"stage": "filed", "ticket": ticket, "text": m.text}
            tx.append(stream, "message", self.now(), m.user, state, m.source_id, expected_seq=seq)
            tx.append(ticket, "ticket_filed", self.now(), state["name"],
                      {"draft": state["draft"], "requester": state["name"], "conversation": m.conversation})
        return Reply("filed", f"Filed as {ticket} with {TEAMS[d['team']]}. Target date {d['target_date']}. "
                              "Reply here to add anything.", ticket)
