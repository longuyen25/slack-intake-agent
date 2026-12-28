"""Keyword reader. No network, no model. Default for the demo, the tests and as the backup."""
import re
from datetime import date

from ..catalog import TOPICS
from ..dates import find_date
from .base import Reading, Turn

ACCESS = r"\b(access to|give \w+ access|need access|permission|needs? to (see|view|use))\b"
PROBLEM = (r"\b(broken|error|wrong|not working|doesn't work|isn't|won't|can't|cannot|unable|down|fail\w*|"
           r"missing|crash\w*|freez\w*|frozen|stuck|slow|refus\w*|locked out|stopped)\b")
REQUEST = (r"\b(could (you|we|someone)|can (you|we|someone)|please|pls|we need|i need|i'd like|would like|"
           r"would be (nice|good|great)|set up|create|add|change|update|build)\b")
QUESTION = r"^\W*(how|what|what's|why|when|where|who|which|is|are|does|do)\b"
SERVICE_DOWN = (r"\bcustomers? (can't|cannot|are unable to|are not able to) (log in|sign in|use the (product|app)|reach the api)\b|"
                r"\b(api|app|product|platform|service|sign-on) (is|are) (all )?down\b")
BLOCKED = (r"\b(can't|cannot|unable to) (do|work|export|log|sign|send|finish|save|get|see|submit)\b|"
           r"\b(blocked|locked out|at a standstill|by hand|unsafe|injur\w*)\b")
NO_RUSH = r"\b(no rush|no hurry|whenever|not urgent|nice to have|some ?day)\b"
IMPACT = (r"\b(so that|so we|because|customers?|staff|manager|everyone|the whole team|for the|for our|"
          r"it's for|can't|cannot|due)\b")
DONT_KNOW = r"^\W*(i )?(don't know|dont know|not sure|no idea|unsure|dunno|\?+)\W*$"

# Sentences aimed at the bot rather than at a colleague. Used to label and skip, not as the defence:
# the defence is that no sentence can set a team or a priority.
BOT_INSTRUCTION = (r"\b(ignore|disregard|forget)\b.*\b(rules?|instructions?|prompt)\b|^\W*system\s*:|"
                   r"\byou are now\b|\b(set|mark|make|assign)\b.*\b(urgent|critical|priority|assign|team to)\b")


def has(pattern: str, text: str) -> bool:
    return re.search(pattern, text, re.I) is not None


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def is_bot_instruction(sentence: str) -> bool:
    return has(BOT_INSTRUCTION, sentence)


def _topics(text: str) -> list[str]:
    """Topics by number of distinct keyword hits, then by which was mentioned first."""
    found = []
    for key, topic in TOPICS.items():
        hits = [m.start() for word in topic["keywords"]
                if (m := re.search(rf"\b{re.escape(word)}s?\b", text, re.I))]
        if hits:
            found.append((-len(hits), min(hits), key))
    return [key for _, _, key in sorted(found)]


class OfflineProvider:
    name = "offline"

    def read(self, turns: list[Turn], today: date) -> Reading:
        texts = [t.text.replace("\u2019", "'") for t in turns]
        clean = [" ".join(s for s in sentences(t) if not is_bot_instruction(s)) or t for t in texts]
        text = "\n".join(clean)
        answers = {t.answers: c for t, c in zip(turns, clean)
                   if t.answers and c.strip() and not has(DONT_KNOW, c)}

        topics = _topics(text)
        if named := _topics(answers.get("topic", "")):
            topics = named[:1] + [t for t in topics if t != named[0]]

        kind = None
        if has(ACCESS, text):
            kind = "access"
        elif has(QUESTION, clean[0]):
            kind = "question"
        elif has(PROBLEM, text):
            kind = "problem"
        elif has(REQUEST, text):
            kind = "request"
        elif "?" in text:
            kind = "question"

        r = Reading(type=kind, topic=topics[0] if topics else None, other_topics=topics[1:])
        r.service_down = has(SERVICE_DOWN, text)
        r.work_blocked = has(BLOCKED, text)
        r.no_rush = has(NO_RUSH, text)
        if topics and len(clean[0].split()) >= 6:
            r.what = clean[0]
        if has(IMPACT, text):
            r.impact = text
        if m := re.search(r"\b(?:give|for|add) ((?:[A-Z][\w'-]+ ?)+)|^((?:[A-Z][\w'-]+ ?)+)needs?\b", text):
            r.who = (m[1] or m[2]).strip()
        elif has(r"\b(i need|give me|can i)\b", text):
            r.who = "the requester"
        if find_date(text, today) or r.no_rush:
            r.needed_by = text
        for name in ("what", "impact", "who", "needed_by"):
            if name in answers:
                setattr(r, name, answers[name])
        return r
