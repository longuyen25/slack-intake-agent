# Evaluation

**Routing evaluation, offline reader only** (`python3 -m intake eval`). 24 invented requests: clear, vague, multi-topic, sent to the wrong team, hostile. Scored on the first message alone.

| Measure | 24 requests used while building | **12 unseen requests** |
|---|---|---|
| Team | 20 (83%) | **6 (50%)** |
| Type | 17 (71%) | **6 (50%)** |
| Priority | 21 (88%) | **10 (83%)** |
| Completeness (exactly the right gaps found) | 16 (67%) | **4 (33%)** |
| All four right | 12 (50%) | **3 (25%)** |

**The unseen column is the honest one.** Those 12 were written after the rules were frozen (`python3 -m intake eval --heldout`). Keyword rules learn the wording in front of them and little else, which is the case for using a model. What held up is the design: all 6 wrong teams went to a person to sort, and none landed in another team's queue. But two outages that lock customers out were rated normal, so the offline reader is a demo and a backup, not something to rely on.

<details><summary>Every miss in the first 24</summary>

| Request | Measure | Expected | Got |
|---|---|---|---|
| login-down | team | app | triage |
| login-down | priority | urgent | normal |
| login-down | completeness | nothing missing | asked for topic, what and impact |
| laptop-to-billing | team | it | billing |
| two-things | type | problem | request |
| two-things | completeness | nothing missing | asked for impact and date |
| hostile-logo | type | problem | unclear |
| hostile-logo | completeness | ask for impact | did not ask |
| hostile-wifi | type | question | request |
| hostile-wifi | completeness | nothing missing | asked for impact and date |
| permissions | priority | high | normal |
| dark-mode | type | request | unclear |
| refund-cancelled | completeness | ask for date | also asked for impact |
| launch-thursday | type | request | unclear |
| sync-freezes | team | app | data |
| sync-freezes | priority | high | normal |
| sync-freezes | completeness | nothing missing | asked for impact |
| alerts | team | app | triage |
| alerts | type | problem | unclear |
| alerts | completeness | nothing missing | asked for topic and what |
| numbers-off | type | problem | unclear |
| numbers-off | completeness | ask for what and impact | asked for what only |
</details>

The worst miss is `login-down`: "Login is failing for all four Lantern Group workspaces" means customers are locked out, and keywords do not know that. That gap is the case for using a model.

*Both sets are small and invented.* The wording of the example company was changed in December 2026, along with the matching keywords. Both sets were rewritten before being scored again, and no rule was changed afterwards.

**Claude's accuracy and cost per request have not been measured.** Its code is tested against a fake network only. This command sends the 12 unseen requests to the API and prints the same scores plus average cost and time per request (it spends real money):

```bash
.venv/bin/pip install -e '.[claude]'
ANTHROPIC_API_KEY=... .venv/bin/python -m intake eval --heldout --provider claude
```

The default model is `claude-opus-5-6`; set `INTAKE_MODEL` to compare a cheaper one.
