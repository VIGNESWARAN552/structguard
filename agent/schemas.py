"""
Pydantic schemas — the strict contracts StructGuard enforces on every LLM response.
Every field is typed, validated, and documented. If the LLM hallucinates a wrong
type or key name, Pydantic raises a ValidationError and the agent retries.
"""

from __future__ import annotations

from decimal import Decimal
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator, model_validator


# ---------------------------------------------------------------------------
# Shared base
# ---------------------------------------------------------------------------

class AgentMeta(BaseModel):
    """Metadata automatically added to every agent response."""

    mode: str = Field(..., description="Agent mode that produced this output, e.g. 'sip'")
    attempts: int = Field(..., ge=1, description="Number of LLM calls needed to get valid output")
    latency_ms: float = Field(..., ge=0, description="Total wall-clock time in milliseconds")


# ---------------------------------------------------------------------------
# Mode 1: SIP (Systematic Investment Plan) Projections
# ---------------------------------------------------------------------------

class SIPResult(BaseModel):
    """
    Validated result for a Systematic Investment Plan (SIP) projection query.

    Example input:
        "SIP of ₹5000/month for 10 years at 12% annual returns"

    Every numeric field is a float so downstream systems can use it directly
    without any string-parsing.
    """

    monthly_investment: float = Field(
        ..., gt=0, description="Monthly SIP amount in INR"
    )
    annual_rate_pct: float = Field(
        ..., gt=0, le=100, description="Expected annual return rate as a percentage"
    )
    tenure_years: int = Field(
        ..., gt=0, le=50, description="Investment tenure in years"
    )
    total_invested: float = Field(
        ..., gt=0, description="Total principal invested (monthly_investment × months)"
    )
    projected_value: float = Field(
        ..., gt=0, description="Corpus value at end of tenure with compounding"
    )
    wealth_gained: float = Field(
        ..., description="Profit = projected_value − total_invested"
    )
    absolute_return_pct: float = Field(
        ..., description="(wealth_gained / total_invested) × 100"
    )
    monthly_breakdown: Optional[List[dict]] = Field(
        default=None,
        description="Optional year-by-year corpus breakdown list"
    )
    assumptions: str = Field(
        ..., description="Key assumptions made (e.g. CAGR, compounding frequency)"
    )
    meta: Optional[AgentMeta] = None

    @field_validator("wealth_gained")
    @classmethod
    def validate_wealth_gained(cls, v: float, info) -> float:
        # Soft check — allow small floating point drift
        data = info.data
        if "projected_value" in data and "total_invested" in data:
            expected = round(data["projected_value"] - data["total_invested"], 2)
            if abs(v - expected) > 1.0:
                raise ValueError(
                    f"wealth_gained {v} doesn't match projected_value - total_invested = {expected}"
                )
        return round(v, 2)

    @model_validator(mode="after")
    def validate_absolute_return(self) -> "SIPResult":
        if self.total_invested and self.total_invested > 0:
            expected = round((self.wealth_gained / self.total_invested) * 100, 2)
            if abs(self.absolute_return_pct - expected) > 0.5:
                raise ValueError(
                    f"absolute_return_pct {self.absolute_return_pct} ≠ expected {expected}"
                )
        return self


# ---------------------------------------------------------------------------
# Mode 2: Loan Analysis (EMI Calculator)
# ---------------------------------------------------------------------------

class LoanType(str, Enum):
    HOME = "home"
    PERSONAL = "personal"
    CAR = "car"
    EDUCATION = "education"
    BUSINESS = "business"


class EMIOption(BaseModel):
    """A single EMI scenario (e.g., different tenures or rates)."""

    label: str = Field(..., description="Human-readable label, e.g. '20-year @ 8.5%'")
    tenure_years: int = Field(..., gt=0)
    annual_rate_pct: float = Field(..., gt=0, le=40)
    emi: float = Field(..., gt=0, description="Equated Monthly Instalment in INR")
    total_payment: float = Field(..., gt=0)
    total_interest: float = Field(..., ge=0)
    interest_to_principal_ratio: float = Field(
        ..., ge=0, description="total_interest / principal"
    )


class LoanResult(BaseModel):
    """
    Validated result for a loan / EMI analysis query.

    Example input:
        "₹30 lakh home loan at 8.5% for 20 years, show comparison with 15-year tenure"
    """

    loan_type: LoanType
    principal: float = Field(..., gt=0, description="Loan principal in INR")
    options: List[EMIOption] = Field(
        ..., min_length=1, description="One or more EMI scenarios"
    )
    recommendation: str = Field(
        ...,
        description="Agent's recommendation with clear reasoning (e.g. 'Choose 15 years — saves ₹X in interest')"
    )
    meta: Optional[AgentMeta] = None


# ---------------------------------------------------------------------------
# Mode 3: Market Summary (NIFTY / SENSEX parser)
# ---------------------------------------------------------------------------

class MarketSentiment(str, Enum):
    BULLISH = "bullish"
    BEARISH = "bearish"
    NEUTRAL = "neutral"
    HIGHLY_BULLISH = "highly_bullish"
    HIGHLY_BEARISH = "highly_bearish"


class IndexSummary(BaseModel):
    """Parsed snapshot of a single market index."""

    name: str = Field(..., description="Index name, e.g. 'NIFTY 50' or 'SENSEX'")
    current_value: float = Field(..., gt=0)
    change_points: float = Field(..., description="Absolute change from previous close")
    change_pct: float = Field(..., description="Percentage change from previous close")
    day_high: float = Field(..., gt=0)
    day_low: float = Field(..., gt=0)
    week_52_high: float = Field(..., gt=0)
    week_52_low: float = Field(..., gt=0)
    sentiment: MarketSentiment

    @model_validator(mode="after")
    def validate_day_range(self) -> "IndexSummary":
        if self.day_low > self.day_high:
            raise ValueError(f"day_low ({self.day_low}) > day_high ({self.day_high})")
        if self.week_52_low > self.week_52_high:
            raise ValueError("week_52_low > week_52_high")
        return self


class MarketSummary(BaseModel):
    """
    Validated parsed market summary from raw/unstructured text.

    Example input:
        A copy-pasted dump of market data from a financial news page.
    """

    date: str = Field(..., description="Market date in YYYY-MM-DD format")
    indices: List[IndexSummary] = Field(..., min_length=1)
    top_gainers: List[str] = Field(default_factory=list, description="Ticker symbols")
    top_losers: List[str] = Field(default_factory=list, description="Ticker symbols")
    overall_sentiment: MarketSentiment
    analyst_note: str = Field(
        ..., description="1-2 sentence structured market commentary"
    )
    meta: Optional[AgentMeta] = None
