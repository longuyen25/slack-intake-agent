import sqlite3

import pytest
from conftest import NOW

from intake.store import Conflict, Store
from intake.tickets import act, get_ticket

SQL = ["UPDATE events SET kind = 'x'", "DELETE FROM events",
       "INSERT OR REPLACE INTO events SELECT id, stream, seq, 'x', at, actor, payload, source_id FROM events",
       "INSERT OR REPLACE INTO events SELECT NULL, stream, seq, 'x', at, actor, payload, NULL FROM events"]


@pytest.fixture
def ticket(make_talk):
    talk = make_talk()
    talk.say("The office wifi is slow for everyone.")
    return talk.say("yes").ticket


@pytest.mark.parametrize("sql", SQL)
def test_database_refuses_to_change_history(store, ticket, sql):
    before = store.events()
    db = sqlite3.connect(store.path)
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute(sql)
    db.rollback()
    db.close()
    assert store.events() == before


def test_store_offers_no_way_to_change_or_remove():
    assert {n for n in dir(Store) if not n.startswith("_")} == {"events", "seen", "transaction"}


def test_status_comes_from_events(store, ticket):
    seen = [get_ticket(store, ticket).status]
    for kind in ("started", "closed", "reopened"):
        seen.append(act(store, ticket, kind, "Kit", NOW).status)
    assert seen == ["open", "in progress", "closed", "open"]
    assert [e.kind for e in get_ticket(store, ticket).history] == ["ticket_filed", "started", "closed", "reopened"]


def test_moving_the_date_keeps_the_first_promise(store, ticket):
    first = get_ticket(store, ticket).first_date
    t = act(store, ticket, "date_moved", "Kit", NOW, to="2025-09-01")
    assert (t.first_date, t.current_date.isoformat()) == (first, "2025-09-01")


def test_actions_that_make_no_sense_are_refused(store, ticket):
    act(store, ticket, "closed", "Kit", NOW)
    for kind, extra in [("started", {}), ("closed", {}), ("assigned", {"team": "data"})]:
        with pytest.raises(ValueError):
            act(store, ticket, kind, "Kit", NOW, **extra)
    act(store, ticket, "reopened", "Kit", NOW)
    with pytest.raises(ValueError, match="Unknown team"):
        act(store, ticket, "assigned", "Kit", NOW, team="nobody")


def test_half_a_change_is_never_saved(store, ticket):
    before = store.events()
    with pytest.raises(Conflict):
        with store.transaction() as tx:
            tx.append("a", "x", NOW, "Kit", {})
            tx.append(ticket, "started", NOW, "Kit", {}, expected_seq=99)
    assert store.events() == before
