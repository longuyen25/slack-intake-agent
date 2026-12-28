"""Plays sample conversations through the real engine. No Slack, no network."""
import json
import logging
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from .engine import Engine, Message
from .providers import ProviderError, make_provider
from .store import Store
from .tickets import all_tickets

SAMPLES = Path(__file__).parent.parent / "samples" / "conversations.json"
START = datetime(2025, 6, 10, 9, 0, tzinfo=timezone.utc)


class DownProvider:
    name = "down"

    def read(self, turns, today):
        raise ProviderError("simulated outage")


def _say(who: str, text: str) -> None:
    lines = text.split("\n")
    print(f"  {who:>16} | {lines[0]}")
    for line in lines[1:]:
        print(f"  {'':>16} | {line}")


def run(provider_name: str | None = None, path: Path = SAMPLES) -> list:
    provider = make_provider(provider_name)
    logging.getLogger("intake.engine").setLevel(logging.ERROR)  # the simulated outage is announced below
    with tempfile.TemporaryDirectory() as folder:
        store = Store(f"{folder}/replay.db")
        for n, sample in enumerate(json.loads(path.read_text()), 1):
            print(f"\n{n}. {sample['title']}\n")
            if sample.get("provider_down"):
                print("  (simulated outage: every call to the reader fails)")
            engine = Engine(store, DownProvider() if sample.get("provider_down") else provider, now=lambda: START)
            for i, text in enumerate(sample["messages"]):
                message = Message(f"sample-{n}", f"sample-{n}-{i}", sample["user"], text)
                for delivery in range(2 if sample.get("redeliver") else 1):
                    _say(sample["user"] if delivery == 0 else "(sent again)", text)
                    reply = engine.handle(message)
                    _say("intake", reply.text or f"({reply.kind}: no second reply, no second ticket)")
        found = all_tickets(store)
        print("\nTickets filed\n")
        for t in found:
            print(f"  {t.id:<5} {t.team:<11} {t.draft['priority']:<7} {t.draft['type'] or 'unclear':<9} {t.draft['summary']}")
        return found
