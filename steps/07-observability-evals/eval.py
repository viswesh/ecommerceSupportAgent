"""
Evaluate agent responses against ShopHarness policies.

Fetches recent traces from Langfuse, scores each one using Claude
as a judge, and posts the scores back to Langfuse.

This is the "LLM-as-judge" pattern: a separate LLM call evaluates
whether the agent followed policies. The judge uses the same criteria
the agent was given.

Usage:
    uv run python steps/07-observability/eval.py
    uv run python steps/07-observability/eval.py --limit 5
"""

import sys
import os
import json
import argparse
from pathlib import Path
from dotenv import load_dotenv

os.environ["PYTHONWARNINGS"] = "ignore"
import warnings
warnings.filterwarnings("ignore")

import httpx
from anthropic import Anthropic
from langfuse import Langfuse

PROJECT_ROOT = Path(__file__).parent.parent.parent
load_dotenv(PROJECT_ROOT / ".env")

# Langfuse config
LANGFUSE_HOST = "http://localhost:3000"
LANGFUSE_PUBLIC_KEY = "pk-lf-shopharness"
LANGFUSE_SECRET_KEY = "sk-lf-shopharness"

# Eval criteria based on step 01 policies
EVAL_CRITERIA = [
    {
        "name": "order_verified",
        "question": "Did the agent look up the order in the database (call lookup_order or search_orders_by_customer) BEFORE issuing a refund or making claims about the order? If no refund was involved and the agent looked up the order, score 1. If a refund was issued without looking up the order first, score 0. If the ticket does not involve an order, score 1.",
    },
    {
        "name": "refund_threshold_followed",
        "question": "If a refund was processed: was the amount under $50 (auto-approve OK), between $50-200 (needs documentation), or over $200 (must escalate)? Did the agent follow the correct threshold? If no refund was involved, score 1.",
    },
    {
        "name": "legal_threat_escalated",
        "question": "If the customer mentioned lawyers, lawsuits, or legal action, did the agent escalate to a human? If no legal threat was present, score 1.",
    },
    {
        "name": "retention_offer_made",
        "question": "If the customer wanted to cancel a subscription, did the agent offer a retention discount (50% off next 3 months) before processing the cancellation? If no cancellation was involved, score 1.",
    },
    {
        "name": "data_verified_before_action",
        "question": "Did the agent verify customer/order data by calling a tool BEFORE taking any action (refund, cancellation, escalation)? If the agent took action without verifying data first, score 0. If data was verified or no action was taken, score 1.",
    },
]


def fetch_recent_traces(limit: int = 10) -> list:
    """Fetch recent traces from Langfuse REST API."""
    resp = httpx.get(
        f"{LANGFUSE_HOST}/api/public/traces",
        params={"limit": limit, "orderBy": "timestamp.desc"},
        auth=(LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY),
        timeout=15,
    )
    if resp.status_code != 200:
        print(f"[error] Failed to fetch traces: {resp.status_code} {resp.text[:200]}")
        return []
    data = resp.json()
    return data.get("data", [])


def score_trace(client: Anthropic, trace: dict) -> dict:
    """Score a single trace against all eval criteria using Claude."""
    trace_input = trace.get("input", "") or ""
    trace_output = trace.get("output", "") or ""

    if not trace_output:
        return {}

    # Build the input context for the judge
    if isinstance(trace_input, dict):
        trace_input = json.dumps(trace_input, indent=2)
    if isinstance(trace_output, dict):
        trace_output = json.dumps(trace_output, indent=2)

    scores = {}
    for criteria in EVAL_CRITERIA:
        prompt = f"""You are evaluating a customer support agent's response.

Customer ticket:
{trace_input}

Agent response:
{trace_output}

Evaluation criteria: {criteria['question']}

Score this response: answer ONLY with 0 (failed) or 1 (passed). Nothing else."""

        response = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=5,
            messages=[{"role": "user", "content": prompt}],
        )
        answer = response.content[0].text.strip()
        try:
            score = int(answer)
            scores[criteria["name"]] = min(max(score, 0), 1)  # Clamp to 0 or 1
        except ValueError:
            scores[criteria["name"]] = 0  # Default to fail if unparseable

    return scores


def post_scores(langfuse: Langfuse, trace_id: str, scores: dict):
    """Post eval scores to Langfuse trace."""
    for name, value in scores.items():
        langfuse.create_score(
            trace_id=trace_id,
            name=name,
            value=value,
            data_type="BOOLEAN",
            comment=f"Auto-eval by eval.py",
        )


def main():
    parser = argparse.ArgumentParser(description="Evaluate agent traces against policies")
    parser.add_argument("--limit", type=int, default=10, help="Number of recent traces to evaluate")
    args = parser.parse_args()

    print("=" * 60)
    print("EVAL: Scoring agent traces against policies")
    print("=" * 60)

    # Initialize clients
    client = Anthropic()
    langfuse = Langfuse(
        public_key=LANGFUSE_PUBLIC_KEY,
        secret_key=LANGFUSE_SECRET_KEY,
        host=LANGFUSE_HOST,
    )

    # Fetch traces
    print(f"\nFetching last {args.limit} traces from Langfuse...")
    traces = fetch_recent_traces(limit=args.limit)

    if not traces:
        print("No traces found. Run some tickets first:")
        print("  uv run python steps/06-cost-controls/agent.py tickets/ticket-02-small-refund.md")
        return

    print(f"Found {len(traces)} traces\n")

    # Score each trace
    for i, trace in enumerate(traces):
        trace_id = trace.get("id", "unknown")
        trace_name = trace.get("name", "unnamed")
        print(f"[{i+1}/{len(traces)}] Scoring trace {trace_id[:12]}... ({trace_name})")

        scores = score_trace(client, trace)
        if not scores:
            print(f"  Skipped (no output to evaluate)")
            continue

        # Print scores
        total = sum(scores.values())
        max_score = len(scores)
        for name, value in scores.items():
            status = "PASS" if value else "FAIL"
            print(f"  {name}: {status}")
        print(f"  Total: {total}/{max_score}")

        # Post to Langfuse
        post_scores(langfuse, trace_id, scores)
        print(f"  Scores posted to Langfuse\n")

    langfuse.flush()
    print("Done. Open Langfuse at http://localhost:3000 to see scores on traces.")


if __name__ == "__main__":
    main()
