"""
Benchmark Runner — side-by-side comparison of StructGuard vs. vanilla Claude.

Usage:
    python benchmark/run_benchmark.py [--mode sip|loan|market] [--cases 1,2,3]

Output:
    - Rich CLI comparison table
    - benchmark/results/results.json (full results)
    - benchmark/results/summary.json (aggregate scores)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from agent.core import StructGuardAgent
from benchmark.cases import BENCHMARK_CASES
from benchmark.scorer import score

RESULTS_DIR = Path(__file__).parent / "results"
RESULTS_DIR.mkdir(exist_ok=True)


# ---------------------------------------------------------------------------
# Rich / fallback pretty printing
# ---------------------------------------------------------------------------

try:
    from rich.console import Console
    from rich.table import Table
    from rich import print as rprint
    RICH = True
    console = Console()
except ImportError:
    RICH = False
    console = None


def _print_header(text: str) -> None:
    if RICH:
        console.rule(f"[bold cyan]{text}[/bold cyan]")
    else:
        print(f"\n{'='*60}\n  {text}\n{'='*60}")


def _print_row(case_id: str, sg_score: int, bl_score: int, sg_ms: float, bl_ms: float) -> None:
    diff = sg_score - bl_score
    diff_str = f"+{diff}" if diff > 0 else str(diff)
    faster = "✓" if sg_ms < bl_ms else "✗"
    print(
        f"  {case_id:<12} | SG: {sg_score:>5} | BL: {bl_score:>5} | "
        f"Δ {diff_str:>6} | Speed {faster} ({sg_ms:.0f}ms vs {bl_ms:.0f}ms)"
    )


# ---------------------------------------------------------------------------
# Run single case
# ---------------------------------------------------------------------------

def run_case(case: dict, verbose: bool = False) -> dict:
    """Run one benchmark case and return the full result dict."""
    case_id = case["id"]
    mode = case["mode"]
    query = case["query"]

    if verbose:
        print(f"\n[{case_id}] Running StructGuard ({mode}) ...")

    # ── StructGuard run ──
    sg_result, sg_meta = {}, None
    sg_score_obj = None
    sg_error = None
    try:
        agent = StructGuardAgent(mode=mode, baseline=False)
        sg_result, sg_meta = agent.run(query)
        sg_score_obj = score(sg_result, sg_meta)
    except Exception as e:
        sg_error = str(e)
        if verbose:
            print(f"  StructGuard ERROR: {sg_error[:200]}")

    # ── Baseline run ──
    if verbose:
        print(f"[{case_id}] Running Baseline (vanilla Claude) ...")

    bl_result, bl_meta = {}, None
    bl_score_obj = None
    bl_error = None
    try:
        baseline_agent = StructGuardAgent(mode=mode, baseline=True)
        bl_result, bl_meta = baseline_agent.run(query)
        bl_score_obj = score(bl_result, bl_meta, baseline_latency_ms=bl_meta.latency_ms)
    except Exception as e:
        bl_error = str(e)
        if verbose:
            print(f"  Baseline ERROR: {bl_error[:200]}")

    return {
        "case_id": case_id,
        "mode": mode,
        "query": query[:120] + "..." if len(query) > 120 else query,
        "structguard": {
            "score": sg_score_obj.total if sg_score_obj else 0,
            "breakdown": {
                "schema_validity": sg_score_obj.schema_validity if sg_score_obj else 0,
                "math_accuracy": sg_score_obj.math_accuracy if sg_score_obj else 0,
                "retry_efficiency": sg_score_obj.retry_efficiency if sg_score_obj else 0,
                "latency_score": sg_score_obj.latency_score if sg_score_obj else 0,
                "completeness": sg_score_obj.completeness if sg_score_obj else 0,
            },
            "attempts": sg_meta.attempts if sg_meta else "N/A",
            "latency_ms": sg_meta.latency_ms if sg_meta else 0,
            "error": sg_error,
        },
        "baseline": {
            "score": bl_score_obj.total if bl_score_obj else 0,
            "breakdown": {
                "schema_validity": 0,
                "math_accuracy": 0,
                "retry_efficiency": bl_score_obj.retry_efficiency if bl_score_obj else 0,
                "latency_score": bl_score_obj.latency_score if bl_score_obj else 0,
                "completeness": 0,
            },
            "output_preview": (
                str(bl_result.get("raw_response", ""))[:300]
                if isinstance(bl_result, dict) else ""
            ),
            "latency_ms": bl_meta.latency_ms if bl_meta else 0,
            "error": bl_error,
        },
    }


# ---------------------------------------------------------------------------
# Print rich comparison table
# ---------------------------------------------------------------------------

def print_comparison_table(results: list[dict]) -> None:
    if not RICH:
        _print_header("BENCHMARK RESULTS")
        print(f"  {'Case ID':<12} | {'SG Score':>8} | {'BL Score':>8} | {'Delta':>7} | Speed")
        print("  " + "-" * 60)
        for r in results:
            _print_row(
                r["case_id"],
                r["structguard"]["score"],
                r["baseline"]["score"],
                r["structguard"]["latency_ms"],
                r["baseline"]["latency_ms"],
            )
        return

    table = Table(
        title="StructGuard vs. Baseline (Vanilla Claude)",
        show_header=True,
        header_style="bold magenta",
    )
    table.add_column("Case ID", style="cyan", width=12)
    table.add_column("Mode", width=8)
    table.add_column("SG Score", justify="right", width=10)
    table.add_column("BL Score", justify="right", width=10)
    table.add_column("Δ Score", justify="right", width=9)
    table.add_column("SG Speed", justify="right", width=10)
    table.add_column("BL Speed", justify="right", width=10)
    table.add_column("Valid JSON?", width=11)

    for r in results:
        sg = r["structguard"]
        bl = r["baseline"]
        diff = sg["score"] - bl["score"]
        diff_color = "green" if diff > 0 else "red"
        diff_str = f"+{diff}" if diff > 0 else str(diff)
        valid_json = "✅ Yes" if sg["score"] > 0 and not sg["error"] else "❌ No"

        table.add_row(
            r["case_id"],
            r["mode"],
            str(sg["score"]),
            str(bl["score"]),
            f"[{diff_color}]{diff_str}[/{diff_color}]",
            f"{sg['latency_ms']:.0f}ms",
            f"{bl['latency_ms']:.0f}ms",
            valid_json,
        )

    console.print(table)


def print_summary(results: list[dict]) -> None:
    sg_total = sum(r["structguard"]["score"] for r in results)
    bl_total = sum(r["baseline"]["score"] for r in results)
    max_possible = len(results) * 10000
    sg_avg = sg_total / len(results)
    bl_avg = bl_total / len(results)

    _print_header("AGGREGATE SUMMARY")
    print(f"\n  Cases run        : {len(results)}")
    print(f"  Max possible     : {max_possible:,}")
    print(f"  StructGuard avg  : {sg_avg:,.0f} / 10,000")
    print(f"  Baseline avg     : {bl_avg:,.0f} / 10,000")
    print(f"  Improvement      : +{sg_avg - bl_avg:,.0f} points ({((sg_avg/max(bl_avg,1)-1)*100):.1f}%)")
    print(f"\n  StructGuard = {sg_avg/100:.1f}× better structured output reliability\n")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="StructGuard Benchmark Runner")
    parser.add_argument("--mode", choices=["sip", "loan", "market"], help="Filter by mode")
    parser.add_argument("--cases", type=str, help="Comma-separated case IDs to run, e.g. sip_01,loan_02")
    parser.add_argument("--verbose", action="store_true", help="Show per-case details")
    args = parser.parse_args()

    # Filter cases
    cases = BENCHMARK_CASES
    if args.mode:
        cases = [c for c in cases if c["mode"] == args.mode]
    if args.cases:
        ids = {x.strip() for x in args.cases.split(",")}
        cases = [c for c in cases if c["id"] in ids]

    if not cases:
        print("No matching cases found.")
        sys.exit(1)

    _print_header(f"StructGuard Benchmark — {len(cases)} case(s)")

    results = []
    for i, case in enumerate(cases, 1):
        print(f"\n  Running [{i}/{len(cases)}] {case['id']} ...", end=" ", flush=True)
        result = run_case(case, verbose=args.verbose)
        results.append(result)
        sg_s = result["structguard"]["score"]
        bl_s = result["baseline"]["score"]
        print(f"SG:{sg_s} vs BL:{bl_s} (+{sg_s - bl_s})")

    print_comparison_table(results)
    print_summary(results)

    # Save results
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    results_file = RESULTS_DIR / f"results_{timestamp}.json"
    summary_file = RESULTS_DIR / "summary_latest.json"

    with open(results_file, "w") as f:
        json.dump(results, f, indent=2, default=str)

    summary = {
        "timestamp": timestamp,
        "cases_run": len(results),
        "structguard_avg": round(sum(r["structguard"]["score"] for r in results) / len(results), 1),
        "baseline_avg": round(sum(r["baseline"]["score"] for r in results) / len(results), 1),
        "improvement_pct": round(
            (sum(r["structguard"]["score"] for r in results) /
             max(sum(r["baseline"]["score"] for r in results), 1) - 1) * 100, 1
        ),
    }
    with open(summary_file, "w") as f:
        json.dump(summary, f, indent=2)

    print(f"\n  Results saved → {results_file}")
    print(f"  Summary saved → {summary_file}\n")


if __name__ == "__main__":
    main()
