# Evaluation

**Routing evaluation, offline reader only** (`python3 -m intake eval`). 24 invented requests: clear, vague, multi-topic, sent to the wrong team, hostile. Scored on the first message alone.

| Measure | 24 requests used while building | **12 unseen requests** |
|---|---|---|
| Team | 23 (96%) | **6 (50%)** |
| Type | 17 (71%) | **6 (50%)** |
| Priority | 21 (88%) | **10 (83%)** |
| Completeness (exactly the right gaps found) | 18 (75%) | **4 (33%)** |
| All four right | 12 (50%) | **3 (25%)** |

**The unseen column is the honest one.** Those 12 were written after the rules were frozen (`python3 -m intake eval --heldout`). Keyword rules learn the wording in front of them and little else, which is the case for using a model. What held up is the design: all 6 wrong teams went to a person to sort, and none landed in another team's queue. But two outages that stop cafes trading were rated normal, so the offline reader is a demo and a backup, not something to rely on.

<details><summary>Every miss in the first 24</summary>

| Request | Measure | Expected | Got |
|---|---|---|---|
| tills-down | priority | urgent | normal |
| tills-down | completeness | nothing missing | asked for impact |
| laptop-to-billing | team | it | billing |
| two-things | type | problem | request |
| two-things | completeness | nothing missing | asked for date |
| hostile-logo | type | problem | unclear |
| hostile-logo | completeness | ask for impact | did not ask |
| hostile-wifi | type | question | request |
| hostile-wifi | completeness | nothing missing | asked for impact and date |
| allergens | priority | high | normal |
| dark-mode | type | request | unclear |
| refund-closed-shop | completeness | ask for date | also asked for impact |
| opening-thursday | type | request | unclear |
| kitchen-screens | priority | high | normal |
| receipts | type | problem | unclear |
| numbers-off | type | problem | unclear |
| numbers-off | completeness | ask for what and impact | asked for what only |
</details>

The worst miss is `tills-down`: "They've had to close the doors" means trading has stopped, and keywords do not know that. That gap is the case for using a model.

*Both sets are small and invented.* Labels were written before scoring, and no rule was changed afterwards.

**Claude's accuracy and cost per request have not been measured.** Its code is tested against a fake network only. This command sends the 12 unseen requests to the API and prints the same scores plus average cost and time per request (it spends real money):

```bash
.venv/bin/pip install -e '.[claude]'
ANTHROPIC_API_KEY=... .venv/bin/python -m intake eval --heldout --provider claude
```

The default model is `claude-opus-5-6`; set `INTAKE_MODEL` to compare a cheaper one.
