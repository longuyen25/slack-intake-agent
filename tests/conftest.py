from datetime import datetime, timezone

import pytest

from intake.engine import Engine, Message
from intake.providers.offline import OfflineProvider
from intake.store import Store

NOW = datetime(2025, 6, 10, 9, 0, tzinfo=timezone.utc)


class Talk:
    """Sends messages as one person in one conversation."""
    def __init__(self, engine, conversation="c1", user="Maya"):
        self.engine, self.conversation, self.user, self.count = engine, conversation, user, 0

    def say(self, text, source_id=None, user=None):
        self.count += 1
        return self.engine.handle(Message(self.conversation, source_id or f"{self.conversation}-{self.count}",
                                          user or self.user, text))


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "t.db")


@pytest.fixture
def make_talk(store):
    def make(provider=None, **kw):
        return Talk(Engine(store, provider or OfflineProvider(), now=lambda: NOW), **kw)
    return make
