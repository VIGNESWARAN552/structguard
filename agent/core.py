"""
StructGuard Core Engine.

The main agent class with:
  - LLM call via Anthropic or OpenAI (configurable via env)
  - Auto-retry loop with Pydantic validation error injection
  - Structured vs. Baseline mode for benchmarking
  - Timing and attempt tracking (fed into AgentMeta + scorer)
"""

from __future__ import annotations

import json
import os
import time
from typing import Type, TypeVar

from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError

from agent.prompts import (
    BASELINE_LOAN_PROMPT,
    BASELINE_MARKET_PROMPT,
    BASELINE_SIP_PROMPT,
    BASELINE_SYSTEM_PROMPT,
    RETRY_PROMPT,
    STRUCTURED_LOAN_PROMPT,
    STRUCTURED_MARKET_PROMPT,
    STRUCTURED_SIP_PROMPT,
    STRUCTURED_SYSTEM_PROMPT,
)
from agent.schemas import AgentMeta, LoanResult, MarketSummary, SIPResult

load_dotenv()

T = TypeVar("T", bound=BaseModel)

MAX_RETRIES: int = 3
LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "anthropic").lower()
MODEL_NAME: str = os.getenv("MODEL_NAME", "claude-3-5-haiku-20241022")

# Mode → (structured prompt template, baseline prompt template, schema class)
MODE_CONFIG: dict[str, tuple[str, str, type]] = {
    "sip": (STRUCTURED_SIP_PROMPT, BASELINE_SIP_PROMPT, SIPResult),
    "loan": (STRUCTURED_LOAN_PROMPT, BASELINE_LOAN_PROMPT, LoanResult),
    "market": (STRUCTURED_MARKET_PROMPT, BASELINE_MARKET_PROMPT, MarketSummary),
}


# ---------------------------------------------------------------------------
# LLM call abstraction (supports Anthropic & OpenAI)
# ---------------------------------------------------------------------------

def _call_anthropic(system: str, user: str) -> str:
    """Call Anthropic Claude and return raw text response."""
    import anthropic  # type: ignore

    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    message = client.messages.create(
        model=MODEL_NAME,
        max_tokens=2048,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    return message.content[0].text.strip()


def _call_openai(system: str, user: str) -> str:
    """Call OpenAI and return raw text response."""
    from openai import OpenAI  # type: ignore

    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    oai_model = os.getenv("MODEL_NAME", "gpt-4o-mini")
    response = client.chat.completions.create(
        model=oai_model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        max_tokens=2048,
        response_format={"type": "json_object"},
    )
    return response.choices[0].message.content.strip()


def call_llm(system: str, user: str) -> str:
    """Dispatch to the configured LLM provider."""
    if LLM_PROVIDER == "openai":
        return _call_openai(system, user)
    return _call_anthropic(system, user)


# ---------------------------------------------------------------------------
# JSON extraction — handles stray markdown fences from LLMs
# ---------------------------------------------------------------------------

def _extract_json(text: str) -> str:
    """Strip markdown code fences if present, return clean JSON string."""
    text = text.strip()
    # Remove ```json ... ``` or ``` ... ``` wrappers
    if text.startswith("```"):
        lines = text.split("\n")
        # Drop first and last fence lines
        inner = lines[1:] if lines[0].startswith("```") else lines
        inner = inner[:-1] if inner and inner[-1].strip() == "```" else inner
        text = "\n".join(inner).strip()
    return text


# ---------------------------------------------------------------------------
# Core StructGuard Agent
# ---------------------------------------------------------------------------

class StructGuardAgent:
    """
    The main agent. Given a mode and query, it:
    1. Calls the LLM with a structured system prompt.
    2. Validates the response against the Pydantic schema.
    3. On validation failure, injects the error back into the LLM (retry loop).
    4. Returns a validated schema instance + metadata.
    """

    def __init__(self, mode: str, baseline: bool = False):
        if mode not in MODE_CONFIG:
            raise ValueError(f"Unknown mode '{mode}'. Choose from: {list(MODE_CONFIG)}")

        self.mode = mode
        self.baseline = baseline
        self.structured_template, self.baseline_template, self.schema_class = MODE_CONFIG[mode]

    def run(self, query: str) -> tuple[BaseModel | dict, AgentMeta]:
        """
        Run the agent on a query.

        Returns:
            (result, meta) — validated Pydantic model + AgentMeta with timing/attempts.

        If baseline=True, returns raw LLM text (no validation) for comparison.
        """
        t_start = time.perf_counter()
        attempts = 0

        if self.baseline:
            # Baseline: no schema enforcement, just get the raw response
            system = BASELINE_SYSTEM_PROMPT
            user = self.baseline_template.format(query=query)
            raw = call_llm(system, user)
            elapsed_ms = (time.perf_counter() - t_start) * 1000
            meta = AgentMeta(mode=self.mode, attempts=1, latency_ms=round(elapsed_ms, 2))
            return {"raw_response": raw}, meta

        # Structured mode: enforce schema with retry loop
        system = STRUCTURED_SYSTEM_PROMPT
        user = self.structured_template.format(query=query)

        last_error: str = ""
        last_raw: str = ""

        for attempt in range(1, MAX_RETRIES + 1):
            attempts = attempt

            if attempt > 1:
                # Inject previous error back into prompt
                user = RETRY_PROMPT.format(
                    error=last_error,
                    previous_output=last_raw,
                )

            raw = call_llm(system, user)
            last_raw = raw

            try:
                clean = _extract_json(raw)
                result = self.schema_class.model_validate_json(clean)
                elapsed_ms = (time.perf_counter() - t_start) * 1000
                meta = AgentMeta(
                    mode=self.mode,
                    attempts=attempts,
                    latency_ms=round(elapsed_ms, 2),
                )
                result.meta = meta
                return result, meta

            except (ValidationError, json.JSONDecodeError, ValueError) as e:
                last_error = str(e)
                print(
                    f"  [StructGuard] Attempt {attempt}/{MAX_RETRIES} failed — retrying...\n"
                    f"  Error: {last_error[:200]}"
                )

        elapsed_ms = (time.perf_counter() - t_start) * 1000
        raise RuntimeError(
            f"StructGuard failed after {MAX_RETRIES} attempts.\n"
            f"Last error: {last_error}\n"
            f"Last output: {last_raw}"
        )


# ---------------------------------------------------------------------------
# Convenience functions
# ---------------------------------------------------------------------------

def run_sip(query: str, baseline: bool = False) -> tuple[SIPResult | dict, AgentMeta]:
    """Run SIP projection query."""
    return StructGuardAgent("sip", baseline=baseline).run(query)


def run_loan(query: str, baseline: bool = False) -> tuple[LoanResult | dict, AgentMeta]:
    """Run loan/EMI analysis query."""
    return StructGuardAgent("loan", baseline=baseline).run(query)


def run_market(query: str, baseline: bool = False) -> tuple[MarketSummary | dict, AgentMeta]:
    """Run market summary parsing query."""
    return StructGuardAgent("market", baseline=baseline).run(query)
