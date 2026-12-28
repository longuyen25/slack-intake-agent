import pytest

from intake.engine import MAX_QUESTIONS, MAX_TURNS
from intake.providers import ProviderError, Reading
from intake.tickets import all_tickets, get_ticket

CLEAR = "The churn dashboard is missing Fernwood Logistics, so the manager can't finish the renewal forecast."
OUTAGE = "The API is down for Harborline Health and nothing is syncing."


class Fixed:
    name = "fixed"

    def __init__(self, reading=None, error=None):
        self.reading, self.error, self.calls = reading, error, 0

    def read(self, turns, today):
        self.calls += 1
        if self.error:
            raise self.error
        return self.reading


def test_complete_request_goes_straight_to_a_draft_and_waits(make_talk, store):
    talk = make_talk()
    assert talk.say(CLEAR).kind == "draft"
    assert all_tickets(store) == []          # nothing is filed before the requester agrees
    assert talk.say("Yes!").ticket == "T-1"
    t = get_ticket(store, "T-1")
    assert (t.team, t.draft["type"], t.draft["priority"], t.status) == ("data", "problem", "high", "open")


def test_asks_only_for_what_is_missing(make_talk):
    talk = make_talk()
    assert "What is this about" in talk.say("something is broken, help").text
    assert "exactly" in talk.say("the data sync").text
    assert "Who is affected" in talk.say("They go blank after every update").text
    assert talk.say("The team at Millbrook Bank see yesterday's numbers").kind == "draft"


def test_questions_are_bounded_and_never_repeated(make_talk):
    talk = make_talk(Fixed(Reading(type="request")))
    replies = [talk.say(f"hmm {i}") for i in range(MAX_QUESTIONS + 1)]
    assert [r.kind for r in replies] == ["question"] * MAX_QUESTIONS + ["draft"]
    assert len({r.text for r in replies}) == MAX_QUESTIONS + 1
    assert "Still unknown" in replies[-1].text


def test_model_calls_are_bounded_but_words_are_kept(make_talk, store):
    provider = Fixed(Reading(type="question", topic="billing", what="a price"))
    talk = make_talk(provider)
    for i in range(MAX_TURNS + 3):
        assert talk.say(f"change {i}").kind == "draft"
    assert provider.calls == MAX_TURNS
    talk.say("yes")
    assert get_ticket(store, "T-1").draft["words"][-1] == f"change {MAX_TURNS + 2}"


def test_correction_redrafts_and_cancel_files_nothing(make_talk, store):
    talk = make_talk()
    talk.say(CLEAR)
    assert talk.say("no").kind == "draft"
    assert talk.say("yes but it is Millbrook Bank, not Fernwood Logistics").kind == "draft"
    assert talk.say("cancel").kind == "cancelled"
    assert all_tickets(store) == []


def test_only_the_requester_can_confirm(make_talk, store):
    talk = make_talk()
    talk.say(CLEAR)
    assert talk.say("yes", user="Someone else").kind == "ignored"
    assert all_tickets(store) == []


def test_reply_after_filing_becomes_a_comment(make_talk, store):
    talk = make_talk()
    talk.say(CLEAR)
    talk.say("yes")
    assert talk.say("It is back now").kind == "comment"
    assert get_ticket(store, "T-1").history[-1].payload["text"] == "It is back now"


@pytest.mark.parametrize("error", [ProviderError("503"), TimeoutError(), KeyError("bug")])
def test_provider_down_still_files_a_usable_ticket(make_talk, store, error):
    talk = make_talk(Fixed(error=error))
    assert talk.say(OUTAGE).kind == "draft"
    assert talk.say("yes").ticket == "T-1"
    t = get_ticket(store, "T-1")
    assert t.team == "triage" and t.draft["degraded"]
    assert t.draft["priority"] == "urgent"   # an outage is not buried because the model is out too
    assert t.draft["words"] == [OUTAGE]


def test_ticket_is_filed_even_if_the_backup_fails_too(make_talk, store):
    talk = make_talk(Fixed(error=ProviderError("x")))
    talk.engine.backup = Fixed(error=RuntimeError("x"))
    talk.say(OUTAGE)
    talk.say("yes")
    assert get_ticket(store, "T-1").draft["words"] == [OUTAGE]


def test_same_message_twice_is_handled_once(make_talk, store):
    talk = make_talk()
    talk.say(CLEAR, source_id="a")
    assert talk.say(CLEAR, source_id="a").kind == "duplicate"
    talk.say("yes", source_id="b")
    assert talk.say("yes", source_id="b").kind == "duplicate"
    talk.say("more", source_id="c")
    assert talk.say("more", source_id="c").kind == "duplicate"
    assert len(all_tickets(store)) == 1
    assert len(get_ticket(store, "T-1").history) == 2


def test_same_message_twice_at_the_same_moment(make_talk, store):
    from concurrent.futures import ThreadPoolExecutor
    make_talk().say(CLEAR)
    with ThreadPoolExecutor(8) as pool:
        replies = list(pool.map(lambda _: make_talk().say("yes", source_id="same"), range(8)))
    assert sorted(r.kind for r in replies) == ["duplicate"] * 7 + ["filed"]
    assert len(all_tickets(store)) == 1


def test_different_messages_at_the_same_moment_are_all_kept(make_talk, store):
    from concurrent.futures import ThreadPoolExecutor
    make_talk().say("something is broken")
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda i: make_talk().say(f"detail {i}", source_id=f"d{i}"), range(2)))
    turns = store.events("conv:c1")[-1].payload["turns"]
    assert {t["text"] for t in turns} == {"something is broken", "detail 0", "detail 1"}
