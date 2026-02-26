"""
StructGuard — Main CLI Entrypoint.

Examples:
    python main.py --mode sip --query "SIP of 5000/month for 10 years at 12%"
    python main.py --mode loan --query "30 lakh home loan at 8.5% for 20 years"
    python main.py --mode market --query "NIFTY at 22150, up 312 points today"
    python main.py --mode sip --compare  # also run baseline and show diff
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from agent.core import StructGuardAgent
from benchmark.scorer import score


# ---------------------------------------------------------------------------
# Rich / fallback
# ---------------------------------------------------------------------------

try:
    from rich.console import Console
    from rich.panel import Panel
    from rich.syntax import Syntax
    from rich import print as rprint
    RICH = True
    console = Console()
except ImportError:
    RICH = False


def _pretty_json(data: dict | object) -> str:
    if hasattr(data, "model_dump"):
        data = data.model_dump()
    return json.dumps(data, indent=2, default=str, ensure_ascii=False)


def _print_result(title: str, data, score_obj=None) -> None:
    pretty = _pretty_json(data)
    if RICH:
        console.print(Panel(
            Syntax(pretty, "json", theme="monokai", line_numbers=False),
            title=f"[bold green]{title}[/bold green]",
            border_style="green",
        ))
        if score_obj:
            console.print(str(score_obj))
    else:
        print(f"\n{'='*60}\n  {title}\n{'='*60}")
        print(pretty)
        if score_obj:
            print(str(score_obj))


def _print_baseline(data: dict, meta) -> None:
    raw = data.get("raw_response", "")
    if RICH:
        console.print(Panel(
            raw,
            title="[bold yellow]Baseline (Vanilla Claude — No Schema)[/bold yellow]",
            border_style="yellow",
        ))
        console.print(f"  [dim]Latency: {meta.latency_ms:.0f}ms[/dim]")
    else:
        print(f"\n{'='*60}\n  Baseline (Vanilla Claude — No Schema)\n{'='*60}")
        print(raw)
        print(f"\nLatency: {meta.latency_ms:.0f}ms")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="StructGuard — Zero-Hallucination Financial Agent",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py --mode sip --query "SIP of ₹5000/month for 10 years at 12%"
  python main.py --mode loan --query "30 lakh home loan 8.5% for 20 years"
  python main.py --mode market --query "NIFTY 22150 up 312 pts today"
  python main.py --mode sip --query "..." --compare  (side-by-side vs vanilla Claude)
""",
    )
    parser.add_argument(
        "--mode",
        required=True,
        choices=["sip", "loan", "market"],
        help="Agent mode",
    )
    parser.add_argument(
        "--query",
        required=True,
        help="Your financial query (plain text)",
    )
    parser.add_argument(
        "--compare",
        action="store_true",
        help="Also run vanilla Claude baseline and show score comparison",
    )
    parser.add_argument(
        "--no-score",
        action="store_true",
        help="Skip scoring output",
    )
    args = parser.parse_args()

    # ── StructGuard run ──────────────────────────────────────────────
    if RICH:
        console.rule("[bold cyan]StructGuard Agent[/bold cyan]")
    print(f"\n  Mode  : {args.mode.upper()}")
    print(f"  Query : {args.query}\n")

    try:
        agent = StructGuardAgent(mode=args.mode, baseline=False)
        result, meta = agent.run(args.query)
    except RuntimeError as e:
        print(f"\n❌ Agent failed: {e}")
        sys.exit(1)

    score_obj = None if args.no_score else score(result, meta)
    _print_result(f"StructGuard Output ({meta.attempts} attempt(s), {meta.latency_ms:.0f}ms)", result, score_obj)

    # ── Baseline comparison ──────────────────────────────────────────
    if args.compare:
        if RICH:
            console.rule("[bold yellow]Baseline Comparison[/bold yellow]")

        baseline_agent = StructGuardAgent(mode=args.mode, baseline=True)
        bl_result, bl_meta = baseline_agent.run(args.query)
        _print_baseline(bl_result, bl_meta)

        if not args.no_score:
            bl_score_obj = score(bl_result, bl_meta)
            agent_total = score_obj.total if score_obj else 0
            bl_total = bl_score_obj.total

            if RICH:
                console.print(
                    f"\n[bold]Score Comparison:[/bold]\n"
                    f"  StructGuard : [green]{agent_total:,} / 10,000[/green]\n"
                    f"  Baseline    : [yellow]{bl_total:,} / 10,000[/yellow]\n"
                    f"  Advantage   : [bold green]+{agent_total - bl_total:,} points[/bold green]"
                )
            else:
                print(f"\nScore Comparison:")
                print(f"  StructGuard : {agent_total:,} / 10,000")
                print(f"  Baseline    : {bl_total:,} / 10,000")
                print(f"  Advantage   : +{agent_total - bl_total:,} points")


if __name__ == "__main__":
    main()
