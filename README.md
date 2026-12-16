# grant-regime-change-detector

Offline, pure-function detection of **free-grant regime changes**:
has a recurring free credit / points grant quietly stopped, shrunk,
or is it simply already claimed this period — or missed?

## The problem

Providers often expose a `has_received`-style flag. That flag can stay
`true` forever after a monthly free pack is discontinued, so "flag is
true" does **not** mean "a new grant arrived this period". Checking by
eye each month either misses the discontinuation for months or raises
false alarms on a single odd period.

This tool classifies abstract per-period snapshots you already
collected. It never connects to any site and never sees account data —
only plain numbers.

## Input

One `PeriodSnapshot` per period (day / week / month — caller decides),
oldest first, plus optionally the current period:

| field | meaning |
|---|---|
| `period` | label, e.g. `"2026-05"` (example) |
| `expected_amount` | what the old regime would grant |
| `received_amount` | what actually arrived |
| `has_received` | provider-side flag (may lie by staying true) |
| `balance_change` | optional net balance movement (may be negative) |

## Verdicts

| verdict | meaning |
|---|---|
| `normal` | no anomaly (a short flag-without-receipt run adds a watch note) |
| `already_claimed_this_period` | current period shows an actual receipt |
| `missed_claim` | current period expected a grant, flag false, nothing arrived |
| `regime_discontinued_suspected` | consecutive periods (default 3, example) flagged `has_received` with **no actual receipt** |
| `amount_changed` | latest receipt deviates from the historical median expected amount beyond tolerance (default 5%, example) |
| `insufficient_history` | too few periods to judge the regime |

Key rules:

- `has_received=true` alone is never treated as a receipt; arrival
  evidence is `received_amount > 0` or a positive `balance_change`.
- A single anomalous period never yields
  `regime_discontinued_suspected` — only a consecutive streak does.
- Precedence: discontinued > amount_changed > already_claimed >
  missed_claim > insufficient_history > normal.

## Usage

```python
from src.grant_regime import PeriodSnapshot, detect

# All amounts below are illustrative example values.
history = [PeriodSnapshot(f"2026-0{i}", 100.0, 100.0, True)
           for i in range(1, 5)]
current = PeriodSnapshot("2026-05", 100.0, 0.0, True)
print(detect(history, current))
# {'verdict': 'normal', 'reasons': [..., 'watch: 1 flag-without-receipt...'], ...}
```

Thresholds (`min_history`, `discontinued_streak`,
`amount_tolerance_ratio`) are keyword arguments; see
`config.example.yaml` for the example shape. Every number in this
README and the config is an example, not a real provider value.

## How this differs from nearby tools

- A **daily-claim mechanism auditor** asks whether a claim mechanism
  exists at all; this tool assumes grants existed and asks whether
  the *regime* changed over time.
- A **quota panel staleness detector** compares a usage panel against
  its source to spot a frozen display; this tool never looks at
  panels, only at the grant history sequence.
- **Credit trackers / wallets** record balances and spend; they do
  not classify flag-vs-receipt divergence into regime verdicts.

## Scope

Shell project: structure, interface, and the pure classification
core with tests. No network code, no credentials, no real data.
Invalid input (negative / NaN / Inf amounts, bool-as-number,
non-bool flag) raises `TypeError` / `ValueError`.

## Tests

```bash
python3 -m py_compile src/grant_regime.py tests/test_grant_regime.py
python3 -m unittest discover -s tests -v
```

32 tests covering every verdict, streak boundaries, precedence,
and invalid input.

## License

MIT
