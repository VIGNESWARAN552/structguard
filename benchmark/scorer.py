"""
Performance Scorer — rates StructGuard output on a 1–10,000 scale.

Scoring Formula (5 dimensions × 2,000 max = 10,000 total):

  1. Schema Validity    (0–2000): Did output pass Pydantic validation?
  2. Math Accuracy      (0–2000): Do computed values match known formulas?
  3. Retry Efficiency   (0–2000): Fewer retries = higher score
  4. Latency           (0–2000): Time to first valid output vs. baseline
  5. Completeness      (0–2000): All required fields populated + non-empty?

Baseline (vanilla Claude) is scored on the same scale — it will score 0 on
Schema Validity (output is text, not JSON) and 0 on Math Accuracy.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

from pydantic import BaseModel

from agent.schemas import AgentMeta, LoanResult, MarketSummary, SIPResult


# ---------------------------------------------------------------------------
# Score result container
# ---------------------------------------------------------------------------

@dataclass
class ScoreBreakdown:
    schema_validity: int   # 0–2000
    math_accuracy: int     # 0–2000
    retry_efficiency: int  # 0–2000
    latency_score: int     # 0–2000
    completeness: int      # 0–2000

    @property
    def total(self) -> int:
        return (
            self.schema_validity
            + self.math_accuracy
            + self.retry_efficiency
            + self.latency_score
            + self.completeness
        )

    def __str__(self) -> str:
        bar = "█" * (self.total // 200) + "░" * (50 - self.total // 200)
        return (
            f"\n  ┌─ StructGuard Score ──────────────────────────────┐\n"
            f"  │  Schema Validity   : {self.schema_validity:>5} / 2000            │\n"
            f"  │  Math Accuracy     : {self.math_accuracy:>5} / 2000            │\n"
            f"  │  Retry Efficiency  : {self.retry_efficiency:>5} / 2000            │\n"
            f"  │  Latency           : {self.latency_score:>5} / 2000            │\n"
            f"  │  Completeness      : {self.completeness:>5} / 2000            │\n"
            f"  ├────────────────────────────────────────────────────┤\n"
            f"  │  TOTAL             : {self.total:>5} / 10000           │\n"
            f"  │  {bar} │\n"
            f"  └────────────────────────────────────────────────────┘"
        )


# ---------------------------------------------------------------------------
# Dimension scorers
# ---------------------------------------------------------------------------

def score_schema_validity(result: BaseModel | dict) -> int:
    """
    2000 → output is a validated Pydantic model.
    0    → output is a dict (baseline raw text / validation failed).
    """
    if isinstance(result, dict):
        return 0
    return 2000


def score_math_accuracy(result: BaseModel | dict, mode: str) -> int:
    """
    Check if key computed fields match known financial formulas.
    Returns 0–2000.
    """
    if isinstance(result, dict) or not mode:
        return 0

    tolerance = 0.02  # 2% tolerance

    if mode == "sip" and isinstance(result, SIPResult):
        # Re-compute SIP FV independently
        r = result.annual_rate_pct / 12 / 100
        n = result.tenure_years * 12
        expected_fv = result.monthly_investment * (((1 + r) ** n - 1) / r) * (1 + r)
        expected_total = result.monthly_investment * n

        fv_ok = abs(result.projected_value - expected_fv) / expected_fv < tolerance
        total_ok = abs(result.total_invested - expected_total) / expected_total < tolerance
        wealth_ok = abs(result.wealth_gained - (result.projected_value - result.total_invested)) < 100

        points = sum([fv_ok * 800, total_ok * 600, wealth_ok * 600])
        return int(points)

    if mode == "loan" and isinstance(result, LoanResult):
        correct = 0
        for opt in result.options:
            r = opt.annual_rate_pct / 12 / 100
            n = opt.tenure_years * 12
            expected_emi = result.principal * r * (1 + r) ** n / ((1 + r) ** n - 1)
            if abs(opt.emi - expected_emi) / expected_emi < tolerance:
                correct += 1
        ratio = correct / max(len(result.options), 1)
        return int(ratio * 2000)

    if mode == "market" and isinstance(result, MarketSummary):
        # For market: check all indices have day_low <= current_value <= day_high
        valid = sum(
            1 for idx in result.indices
            if idx.day_low <= idx.current_value <= idx.day_high
        )
        ratio = valid / max(len(result.indices), 1)
        return int(ratio * 2000)

    return 0


def score_retry_efficiency(meta: AgentMeta) -> int:
    """
    Attempts → Score:
      1 attempt  → 2000 (perfect, no retry needed)
      2 attempts → 1400
      3 attempts → 700
      Failed     → 0 (caller should handle)
    """
    attempt_map = {1: 2000, 2: 1400, 3: 700}
    return attempt_map.get(meta.attempts, 0)


def score_latency(latency_ms: float, baseline_ms: Optional[float] = None) -> int:
    """
    Score based on latency vs. a reference.
    - Under 3s    → 2000
    - Under 6s    → 1600
    - Under 10s   → 1200
    - Under 20s   → 800
    - Under 30s   → 400
    - Over 30s    → 200

    If baseline_ms is provided and agent is faster, bonus applies.
    """
    thresholds = [
        (3000, 2000),
        (6000, 1600),
        (10000, 1200),
        (20000, 800),
        (30000, 400),
    ]
    base = 200
    for threshold, points in thresholds:
        if latency_ms < threshold:
            base = points
            break

    # Speed bonus: if faster than baseline by > 20%, add 200
    if baseline_ms and latency_ms < baseline_ms * 0.8:
        base = min(base + 200, 2000)

    return base


def score_completeness(result: BaseModel | dict) -> int:
    """
    Check that all string fields are non-empty and no field is None where unexpected.
    Returns 0–2000.
    """
    if isinstance(result, dict):
        return 0

    total_fields = 0
    populated_fields = 0

    for field_name, field_info in result.model_fields.items():
        if field_name == "meta":
            continue
        value = getattr(result, field_name, None)
        total_fields += 1
        if value is not None:
            if isinstance(value, str) and value.strip():
                populated_fields += 1
            elif isinstance(value, (int, float)) and not math.isnan(value):
                populated_fields += 1
            elif isinstance(value, list) and len(value) > 0:
                populated_fields += 1
            elif isinstance(value, BaseModel):
                populated_fields += 1

    if total_fields == 0:
        return 0
    return int((populated_fields / total_fields) * 2000)


# ---------------------------------------------------------------------------
# Main scorer entry point
# ---------------------------------------------------------------------------

def score(
    result: BaseModel | dict,
    meta: AgentMeta,
    baseline_latency_ms: Optional[float] = None,
) -> ScoreBreakdown:
    """
    Score a StructGuard (or baseline) output across all 5 dimensions.

    Args:
        result: Validated Pydantic model (structured) or dict (baseline).
        meta: AgentMeta with attempt count and latency.
        baseline_latency_ms: Optional latency of the baseline run for comparison.

    Returns:
        ScoreBreakdown with per-dimension scores and total.
    """
    return ScoreBreakdown(
        schema_validity=score_schema_validity(result),
        math_accuracy=score_math_accuracy(result, meta.mode),
        retry_efficiency=score_retry_efficiency(meta),
        latency_score=score_latency(meta.latency_ms, baseline_latency_ms),
        completeness=score_completeness(result),
    )
