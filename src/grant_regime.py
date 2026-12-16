"""Offline detection of free-grant regime changes.

Pure functions over abstract per-period snapshots. No network, no file
I/O, no account data: callers pass plain numbers they already collected.

Core distinction: a ``has_received`` flag is *not* proof that a new
grant arrived this period. Some providers keep returning
``has_received=true`` after a recurring free grant has quietly stopped.
A single flag-without-receipt period is only a watch signal; suspected
discontinuation requires a consecutive streak (see
``discontinued_streak``).
"""
from __future__ import annotations

import math
import statistics
from dataclasses import dataclass
from typing import Any, Optional

VERDICTS = (
    "normal",
    "already_claimed_this_period",
    "missed_claim",
    "regime_discontinued_suspected",
    "amount_changed",
    "insufficient_history",
)


@dataclass(frozen=True)
class PeriodSnapshot:
    """One grant period (day / week / month — caller decides).

    ``expected_amount``: amount the old regime would grant (example
    units; any currency/points scale works).
    ``received_amount``: amount that actually arrived this period.
    ``has_received``: provider-side flag, which may stay true even
    when nothing new arrived.
    ``balance_change``: optional net balance movement this period;
    may be negative when the balance was spent down.
    """

    period: str
    expected_amount: float
    received_amount: float
    has_received: bool
    balance_change: Optional[float] = None


def _check_number(name: str, value: Any, *, allow_negative: bool = False) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a number, not {type(value).__name__}")
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
    if not allow_negative and value < 0:
        raise ValueError(f"{name} must be >= 0")


def _validate(snap: Any) -> None:
    if not isinstance(snap, PeriodSnapshot):
        raise TypeError("snapshots must be PeriodSnapshot instances")
    if not isinstance(snap.period, str) or not snap.period:
        raise ValueError("period must be a non-empty string")
    _check_number("expected_amount", snap.expected_amount)
    _check_number("received_amount", snap.received_amount)
    if not isinstance(snap.has_received, bool):
        raise TypeError("has_received must be a bool")
    if snap.balance_change is not None:
        _check_number("balance_change", snap.balance_change, allow_negative=True)


def _true_receipt(snap: PeriodSnapshot) -> bool:
    """Actual arrival evidence, independent of the provider flag."""
    if snap.received_amount > 0:
        return True
    return snap.balance_change is not None and snap.balance_change > 0


def _flag_without_receipt(snap: PeriodSnapshot) -> bool:
    return snap.has_received and not _true_receipt(snap)


def detect(
    history: list[PeriodSnapshot],
    current: Optional[PeriodSnapshot] = None,
    *,
    min_history: int = 3,
    discontinued_streak: int = 3,
    amount_tolerance_ratio: float = 0.05,
) -> dict:
    """Classify the grant regime from period snapshots.

    ``history`` is oldest-first and excludes ``current`` when given.
    Returns ``{"verdict": str, "reasons": [str], "evidence": dict}``.

    Precedence: regime_discontinued_suspected > amount_changed >
    already_claimed_this_period > missed_claim > insufficient_history
    > normal. Amount change outranks already-claimed because a receipt
    at a new amount is the more informative signal; discontinuation
    outranks everything because it needs the longest evidence chain.
    """
    if not isinstance(history, list):
        raise TypeError("history must be a list")
    for snap in history:
        _validate(snap)
    if current is not None:
        _validate(current)
    for name, value in (("min_history", min_history),
                        ("discontinued_streak", discontinued_streak)):
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{name} must be an int")
        if value < 1:
            raise ValueError(f"{name} must be >= 1")
    _check_number("amount_tolerance_ratio", amount_tolerance_ratio)

    sequence = list(history) + ([current] if current is not None else [])

    # 1) Consecutive flag-without-receipt tail => suspected stop.
    streak = 0
    for snap in reversed(sequence):
        if _flag_without_receipt(snap):
            streak += 1
        else:
            break
    if streak >= discontinued_streak:
        return {
            "verdict": "regime_discontinued_suspected",
            "reasons": [
                f"{streak} consecutive periods flagged has_received "
                "with no actual receipt; a single period would not "
                "be enough to suspect discontinuation"
            ],
            "evidence": {"streak": streak,
                         "periods": [s.period for s in sequence[-streak:]]},
        }

    # Latest snapshot under judgement and its baseline expectations.
    if current is not None:
        latest, baseline = current, history
    elif history:
        latest, baseline = history[-1], history[:-1]
    else:
        latest, baseline = None, []

    # 2) Receipt at a materially different amount than the old regime.
    if latest is not None and _true_receipt(latest) and latest.received_amount > 0:
        expected = [s.expected_amount for s in baseline if s.expected_amount > 0]
        if len(expected) >= min_history:
            median_expected = statistics.median(expected)
            deviation = abs(latest.received_amount - median_expected) / median_expected
            if deviation > amount_tolerance_ratio:
                return {
                    "verdict": "amount_changed",
                    "reasons": [
                        "latest receipt deviates from the historical "
                        "median expected amount beyond tolerance"
                    ],
                    "evidence": {
                        "period": latest.period,
                        "received_amount": latest.received_amount,
                        "median_expected": median_expected,
                        "deviation_ratio": deviation,
                        "tolerance_ratio": amount_tolerance_ratio,
                    },
                }

    # 3) Current period genuinely received.
    if current is not None and _true_receipt(current):
        return {
            "verdict": "already_claimed_this_period",
            "reasons": ["current period shows an actual receipt"],
            "evidence": {"period": current.period,
                         "received_amount": current.received_amount},
        }

    # 4) Current period should have granted but flag and receipt agree: nothing.
    if (current is not None and current.expected_amount > 0
            and not current.has_received and not _true_receipt(current)):
        return {
            "verdict": "missed_claim",
            "reasons": ["current period expected a grant, flag is "
                        "false and nothing arrived"],
            "evidence": {"period": current.period,
                         "expected_amount": current.expected_amount},
        }

    # 5) Not enough history to judge the regime.
    if len(history) < min_history:
        return {
            "verdict": "insufficient_history",
            "reasons": [f"history has {len(history)} period(s), "
                        f"need at least {min_history}"],
            "evidence": {"history_len": len(history), "min_history": min_history},
        }

    reasons = ["no regime anomaly detected"]
    if streak:
        reasons.append(
            f"watch: {streak} flag-without-receipt period(s), below "
            f"the {discontinued_streak}-period discontinuation streak"
        )
    return {"verdict": "normal", "reasons": reasons,
            "evidence": {"streak": streak, "history_len": len(history)}}
