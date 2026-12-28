"""Fakes only. This adapter has not been run against a live workspace."""
import pytest

from intake.engine import Engine
from intake.providers.offline import OfflineProvider
from intake.slack_app import SlackAdapter
from intake.tickets import all_tickets, get_ticket

ASK = "<@U0BOT> The office wifi is slow for everyone &amp; it drops. <!channel>"


class FakeSlack:
    def __init__(self):
        self.posts = []

    def users_info(self, user):
        return {"user": {"real_name": "Maya Lindqvist"}}

    def chat_postMessage(self, **post):
        self.posts.append(post)


@pytest.fixture
def slack():
    return FakeSlack()


@pytest.fixture
def adapter(store, slack):
    return SlackAdapter(Engine(store, OfflineProvider()), slack)


def event(text, ts, kind="message", **extra):
    return {"type": kind, "channel": "C1", "user": "U1", "text": text, "ts": ts, **extra}


def test_mention_then_yes_in_thread_files_a_ticket(adapter, slack, store):
    adapter.on_event(event(ASK, "1.0", "app_mention"))
    adapter.on_event(event("yes", "2.0", thread_ts="1.0"))
    t = get_ticket(store, "T-1")
    assert (t.team, t.requester) == ("it", "Maya Lindqvist")
    assert t.draft["words"] == ["The office wifi is slow for everyone & it drops. <!channel>"]
    assert {p["thread_ts"] for p in slack.posts} == {"1.0"}
    assert "<!channel>" not in slack.posts[0]["text"]     # quoting it must not notify the channel


def test_retry_and_double_subscription_post_once(adapter, slack, store):
    for kind in ("app_mention", "message", "app_mention"):
        adapter.on_event(event(ASK, "1.0", kind))
    assert len(slack.posts) == 1
    for kind in ("app_mention", "message"):
        adapter.on_event(event("<@U0BOT> yes", "2.0", kind, thread_ts="1.0"))
    assert len(slack.posts) == 2 and len(all_tickets(store)) == 1


def test_stays_out_of_other_conversations(adapter, slack):
    adapter.on_event(event("lunch?", "1.0"))
    adapter.on_event(event("sure", "2.0", thread_ts="1.0"))
    adapter.on_event(event("hi", "3.0", bot_id="B1", channel_type="im"))
    adapter.on_event(event("edited", "4.0", subtype="message_changed", channel_type="im"))
    assert slack.posts == []


def test_direct_message_needs_no_mention(adapter, slack):
    adapter.on_event(event("help", "1.0", channel_type="im"))
    assert len(slack.posts) == 1


def test_requester_is_told_when_saving_fails(adapter, slack, monkeypatch):
    monkeypatch.setattr(adapter.engine, "handle", lambda m: 1 / 0)
    adapter.on_event(event("help", "1.0", channel_type="im"))
    assert "send it again" in slack.posts[0]["text"]
