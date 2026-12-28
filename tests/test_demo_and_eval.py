import json

from intake.catalog import PRIORITIES, TEAMS, TYPES
from intake.evaluate import HELDOUT, REQUESTS, score
from intake.providers import ProviderError
from intake.providers.offline import OfflineProvider
from intake.replay import run


def test_demo_files_one_ticket_per_sample():
    assert len(run("offline")) == 6


def test_labels_are_valid():
    requests = json.loads(REQUESTS.read_text())["requests"]
    assert len({r["id"] for r in requests}) == len(requests) >= 20
    for r in requests:
        assert r["team"] in TEAMS and r["priority"] in PRIORITIES and (r["type"] is None or r["type"] in TYPES)


def test_offline_score_matches_the_readme():
    """If this fails the rules or labels changed: rerun the evaluation and update the README."""
    result = score(OfflineProvider())
    assert (result["right"], result["all_right"]) == ({"team": 20, "type": 17, "priority": 21, "missing": 16}, 12)


def test_heldout_score_matches_the_readme():
    result = score(OfflineProvider(), HELDOUT)
    assert (result["right"], result["all_right"]) == ({"team": 6, "type": 6, "priority": 10, "missing": 4}, 3)
    # Every wrong team is "ask a person", never another team's queue.
    assert {got for _, m, _, got in result["failures"] if m == "team"} == {"triage"}


def test_reader_errors_count_as_wrong():
    class Down:
        def read(self, turns, today):
            raise ProviderError("down")
    result = score(Down())
    assert result["errors"] == result["total"] and result["all_right"] == 0
