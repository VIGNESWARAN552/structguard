"""
Benchmark test cases — 5 per mode (15 total).

Each case has:
  - id: unique identifier
  - mode: "sip" | "loan" | "market"
  - query: the raw unstructured input (as a user would type it)
  - expected_keys: top-level keys the structured output MUST contain
"""

from __future__ import annotations

BENCHMARK_CASES: list[dict] = [

    # ─── SIP Cases ────────────────────────────────────────────────────────────

    {
        "id": "sip_01",
        "mode": "sip",
        "query": (
            "I want to invest ₹5,000 every month via SIP for 10 years. "
            "Assume 12% annual returns. What will my corpus be?"
        ),
        "expected_keys": ["monthly_investment", "projected_value", "wealth_gained"],
    },
    {
        "id": "sip_02",
        "mode": "sip",
        "query": (
            "SIP of 15000 rupees per month for 20 years at 14% CAGR. "
            "Calculate total wealth and absolute returns."
        ),
        "expected_keys": ["monthly_investment", "projected_value", "absolute_return_pct"],
    },
    {
        "id": "sip_03",
        "mode": "sip",
        "query": (
            "My friend told me if I invest just Rs 1000/month from age 25 to 60 "
            "with 10% returns, I'll retire rich. Is that correct? Show me the math."
        ),
        "expected_keys": ["tenure_years", "projected_value", "wealth_gained"],
    },
    {
        "id": "sip_04",
        "mode": "sip",
        "query": (
            "SIP -- 25k/month, 15 yrs, expected return 11.5%. Give me projected corpus, "
            "total invested, and profit made."
        ),
        "expected_keys": ["total_invested", "projected_value", "wealth_gained"],
    },
    {
        "id": "sip_05",
        "mode": "sip",
        "query": (
            "Nifty index funds average 13% CAGR. If I put 8000 every month for 7 years, "
            "breakdown my returns."
        ),
        "expected_keys": ["monthly_investment", "annual_rate_pct", "projected_value"],
    },

    # ─── Loan Cases ───────────────────────────────────────────────────────────

    {
        "id": "loan_01",
        "mode": "loan",
        "query": (
            "I want to take a ₹30 lakh home loan at 8.5% interest rate. "
            "Show me EMI for both 15-year and 20-year tenure."
        ),
        "expected_keys": ["loan_type", "principal", "options", "recommendation"],
    },
    {
        "id": "loan_02",
        "mode": "loan",
        "query": (
            "Personal loan of 5 lakh at 14% per annum for 3 years. What is my monthly EMI? "
            "Also compare with 5-year option."
        ),
        "expected_keys": ["options", "recommendation"],
    },
    {
        "id": "loan_03",
        "mode": "loan",
        "query": (
            "Car loan - ₹8,00,000 principal, SBI offering 9.25% rate. I can afford either "
            "5 or 7 year EMI. Which saves me more money overall?"
        ),
        "expected_keys": ["loan_type", "options", "recommendation"],
    },
    {
        "id": "loan_04",
        "mode": "loan",
        "query": (
            "Education loan for 12 lakhs at 10.5% for 10 years. "
            "What is total interest paid and interest to principal ratio?"
        ),
        "expected_keys": ["loan_type", "options"],
    },
    {
        "id": "loan_05",
        "mode": "loan",
        "query": (
            "Business loan 50 lakh at 12% for 5 years. Compare with 7-year option. "
            "Which option makes more sense if I can pay more monthly?"
        ),
        "expected_keys": ["loan_type", "principal", "options", "recommendation"],
    },

    # ─── Market Summary Cases ──────────────────────────────────────────────

    {
        "id": "market_01",
        "mode": "market",
        "query": (
            "Today Feb 26 2026: NIFTY 50 at 22,150.45, up 312 points (+1.43%). "
            "Day range: 21,900 to 22,200. 52-week high 26,277, low 21,964. "
            "Top gainers: RELIANCE, TCS, INFY. Top losers: HDFC, BAJAJ. "
            "Market mood is cautiously optimistic."
        ),
        "expected_keys": ["indices", "overall_sentiment", "analyst_note"],
    },
    {
        "id": "market_02",
        "mode": "market",
        "query": (
            "SENSEX closed at 73,088 today, fell 450 pts (-0.61%). "
            "High was 73,800, low 72,900. 52w high: 85,978, 52w low: 72,488. "
            "IT and FMCG sectors dragged. Top losers: WIPRO, HUL, ITC."
        ),
        "expected_keys": ["indices", "top_losers", "overall_sentiment"],
    },
    {
        "id": "market_03",
        "mode": "market",
        "query": (
            "Nifty Bank: 46,320, -1.2%, range 45,900-46,500. "
            "Nifty IT: 38,450, +2.1%, range 37,800-38,600. "
            "Both indices on Feb 26 2026."
        ),
        "expected_keys": ["indices", "date"],
    },
    {
        "id": "market_04",
        "mode": "market",
        "query": (
            "Market summary 26-Feb-2026: Both NIFTY and SENSEX closed flat. "
            "NIFTY at 22,100 with minimal movement. FII buying seen in banking stocks. "
            "DII selling in IT. Overall neutral session."
        ),
        "expected_keys": ["overall_sentiment", "analyst_note"],
    },
    {
        "id": "market_05",
        "mode": "market",
        "query": (
            "Midcap index crashed today -3.5%, smallcap -4.2%. "
            "NIFTY 50 relatively stable at 22,050 -0.3%. Heavy selling across board. "
            "Only pharma positive. Top gainers: SUNPHARMA, DRREDDY. Highly bearish overall."
        ),
        "expected_keys": ["indices", "overall_sentiment", "top_gainers"],
    },
]
