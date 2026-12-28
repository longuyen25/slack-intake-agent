import threading
import urllib.request
from datetime import date, datetime, timedelta, timezone

import pytest

from intake import reports, seed
from intake.board import make_server, render
from intake.store import Store
from intake.tickets import act, all_tickets, get_ticket

NOW = datetime(2025, 6, 10, 9, 0, tzinfo=timezone.utc)


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    store = Store(tmp_path_factory.mktemp("demo") / "demo.db")
    seed.fill(store)
    return store


def file_wifi(make_talk, n):
    talk = make_talk(conversation=f"w{n}")
    talk.say("The office wifi is slow for everyone.")
    return talk.say("yes").ticket


def test_report_numbers_by_hand(make_talk, store):
    # Filed 10 June, normal priority, so all three are promised for 24 June.
    early, late, waiting = (file_wifi(make_talk, n) for n in range(3))
    act(store, early, "closed", "Kit", NOW + timedelta(days=4))
    act(store, late, "date_moved", "Kit", NOW + timedelta(days=5), to="2025-07-30")
    act(store, late, "closed", "Kit", NOW + timedelta(days=16))
    row = reports.summarise("all", all_tickets(store), date(2025, 6, 25))
    assert (row.open, row.overdue, row.closed, row.moved) == (1, 1, 2, 1)
    assert row.median_days == 10
    assert row.on_time == 1     # moving the date did not turn the late one into a success
    assert reports.days_late(get_ticket(store, late)) == 2


def test_teams_add_up_to_the_total(demo):
    tickets, today = all_tickets(demo), seed.AS_OF.date()
    total, teams = reports.summarise("all", tickets, today), reports.by_team(tickets, today)
    for name in ("open", "overdue", "closed", "on_time", "moved"):
        assert sum(getattr(r, name) for r in teams) == getattr(total, name)
    assert total.open + total.closed == len(tickets)


def test_demo_history_is_repeatable_and_in_time_order(demo, tmp_path):
    again = Store(tmp_path / "again.db")
    seed.fill(again)
    assert again.events() == demo.events()
    times = [e.at for e in demo.events()]
    assert times == sorted(times)


def test_every_page_of_the_demo_renders(demo):
    for path in ["/", "/reports", *(f"/ticket/{t.id}" for t in all_tickets(demo))]:
        assert render(demo, path, seed.AS_OF)[0] == 200
    for path in ["/ticket/T-999", "/ticket/conv:seed-1", "/ticket/", "/nope"]:
        assert render(demo, path, seed.AS_OF)[0] == 404


def test_empty_board_renders(store):
    assert "Nothing is open" in render(store, "/", NOW)[1]
    assert render(store, "/reports", NOW)[0] == 200


def test_message_text_cannot_inject_html(make_talk, store):
    talk = make_talk(user="<b>Maya</b>")
    talk.say("The wifi is slow for everyone <script>alert(1)</script>")
    talk.say("yes")
    talk.say("<img src=x onerror=alert(1)>")
    for path in ("/", "/ticket/T-1", "/reports"):
        body = render(store, path, NOW)[1]
        assert "<script" not in body and "<img" not in body and "<b>Maya" not in body


def test_server_answers_over_http(demo):
    server = make_server(demo, 0, lambda: seed.AS_OF)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{server.server_port}/reports", timeout=5) as r:
            assert r.status == 200 and b"By team" in r.read()
    finally:
        server.shutdown()
        server.server_close()
