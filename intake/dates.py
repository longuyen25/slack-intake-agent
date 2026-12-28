"""Date arithmetic is done here, never by a model."""
import re
from datetime import date, timedelta

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august",
          "september", "october", "november", "december"]
_MONTH = "(" + "|".join(f"{m[:3]}(?:{m[3:]})?" for m in MONTHS) + ")"
_CUE = r"(?:by|before|on|due|for|until)\s+(?:the\s+)?"


def add_working_days(start: date, days: int) -> date:
    current = start
    while days > 0:
        current += timedelta(days=1)
        if current.weekday() < 5:
            days -= 1
    return current


def working_days_between(start: date, end: date) -> int:
    """Working days after start, up to and including end. Zero if end is not later."""
    days = 0
    while start < end:
        start += timedelta(days=1)
        days += start.weekday() < 5
    return days


def _day_month(day: str, month: str, today: date) -> date | None:
    number = next(i for i, m in enumerate(MONTHS, 1) if m.startswith(month[:3]))
    for year in (today.year, today.year + 1):
        try:
            found = date(year, number, int(day))
        except ValueError:
            return None
        if found >= today:
            return found
    return None


def find_date(text: str, today: date) -> date | None:
    """First future deadline mentioned in the text, or None."""
    t = text.lower()
    if m := re.search(r"\b(\d{4})-(\d\d)-(\d\d)\b", t):
        try:
            return date(*map(int, m.groups()))
        except ValueError:
            return None
    if re.search(r"\b(today|tonight|asap|end of (the )?day)\b", t):
        return today
    if re.search(r"\btomorrow\b", t):
        return today + timedelta(days=1)
    if m := re.search(r"\b(?:in|within) (\d{1,2}|a|one|two) (day|week)s?\b", t):
        count = {"a": 1, "one": 1, "two": 2}.get(m[1]) or int(m[1])
        return today + timedelta(days=count * (7 if m[2] == "week" else 1))
    if re.search(r"\bend of (the |this )?week\b|\bthis week\b", t):
        return today + timedelta(days=(4 - today.weekday()) % 7)
    if re.search(r"\bnext week\b", t):
        return today + timedelta(days=11 - today.weekday())
    if re.search(r"\bend of (the |this )?month\b", t):
        first_of_next = (today.replace(day=1) + timedelta(days=32)).replace(day=1)
        return first_of_next - timedelta(days=1)
    if m := re.search(rf"{_CUE}(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{_MONTH}\b", t):
        return _day_month(m[1], m[2], today)
    if m := re.search(rf"{_CUE}{_MONTH}\s+(\d{{1,2}})(?:st|nd|rd|th)?\b", t):
        return _day_month(m[2], m[1], today)
    for m in re.finditer(r"(?:\b(since|last|every|from)\s+)?\b(" + "|".join(DAYS) + r")\b", t):
        if not m[1]:
            ahead = (DAYS.index(m[2]) - today.weekday()) % 7 or 7
            return today + timedelta(days=ahead)
    return None
