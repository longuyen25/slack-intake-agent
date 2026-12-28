"""Scores a reader on the first message of each labelled request in evals/requests.json."""
import json
import time
from datetime import date
from pathlib import Path

from .policy import build_draft
from .providers import ProviderError, make_provider
from .providers.base import Turn

REQUESTS = Path(__file__).parent.parent / "evals" / "requests.json"
HELDOUT = REQUESTS.with_name("heldout.json")  # written after the rules were frozen
MEASURES = ["team", "type", "priority", "missing"]


def score(provider, path: Path = REQUESTS) -> dict:
    data = json.loads(path.read_text())
    today = date.fromisoformat(data["today"])
    right, failures, errors = dict.fromkeys(MEASURES, 0), [], 0
    all_right, started = 0, time.perf_counter()
    for request in data["requests"]:
        try:
            draft = build_draft(provider.read([Turn(request["text"])], today), [request["text"]], today)
        except ProviderError as error:  # counted as wrong, never hidden behind the backup rules
            errors += 1
            failures.append((request["id"], "all", "a reading", str(error)))
            continue
        wrong = 0
        for m in MEASURES:
            expected, got = request[m], getattr(draft, m)
            if (sorted(expected) == sorted(got)) if m == "missing" else expected == got:
                right[m] += 1
            else:
                wrong += 1
                failures.append((request["id"], m, expected, got))
        all_right += wrong == 0
    total = len(data["requests"])
    return {"total": total, "right": right, "all_right": all_right, "failures": failures, "errors": errors,
            "seconds": (time.perf_counter() - started) / total}


def run(provider_name: str | None = None, path: Path = REQUESTS) -> dict:
    provider = make_provider(provider_name)
    result = score(provider, path)
    total = result["total"]
    print(f"Reader: {provider.name} {getattr(provider, 'model', '')}\nRequests: {total}\n")
    for m in MEASURES:
        label = "completeness" if m == "missing" else m
        print(f"  {label:<14}{result['right'][m]:>3} / {total}  {result['right'][m] / total:.0%}")
    print(f"  {'all four':<14}{result['all_right']:>3} / {total}  {result['all_right'] / total:.0%}")
    print("\nMisses (expected -> got)")
    for name, m, expected, got in result["failures"]:
        print(f"  {name:<20}{'completeness' if m == 'missing' else m:<14}{expected} -> {got}")
    if provider.name == "claude":
        cost = provider.cost
        print(f"\nReader errors: {result['errors']}\nSeconds per request: {result['seconds']:.2f}")
        print(f"Tokens: {provider.input_tokens} in, {provider.output_tokens} out")
        print("Average cost per request: " + (f"${cost / total:.5f}" if cost is not None else "model has no listed price"))
    return result
