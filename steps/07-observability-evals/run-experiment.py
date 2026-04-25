"""
Run the support-tickets dataset through the agent as a Langfuse experiment.

Each dataset item runs through the agent. Each run creates a trace that
gets linked to the experiment run. Existing UI evaluators auto-score the
traces. Result: one experiment run with scores across all 6 tickets,
viewable as a single dashboard view in Langfuse.

This is how teams run regression tests in CI:
1. Code changes
2. Run experiment against dataset
3. Compare scores vs previous runs
4. Block merge if quality drops

Usage:
    uv run python steps/07-observability-evals/run-experiment.py
    uv run python steps/07-observability-evals/run-experiment.py --run-name "haiku-v1"
"""

import os
import sys
import asyncio
import argparse
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv

os.environ["PYTHONWARNINGS"] = "ignore"
import warnings
warnings.filterwarnings("ignore")

from langfuse import Langfuse

PROJECT_ROOT = Path(__file__).parent.parent.parent
load_dotenv(PROJECT_ROOT / ".env")

# Import the agent function from step 07
sys.path.insert(0, str(Path(__file__).parent))
# We import a wrapper that runs the agent and returns the response
import importlib.util

DATASET_NAME = "support-tickets"


def get_langfuse() -> Langfuse:
    return Langfuse(
        public_key="pk-lf-shopharness",
        secret_key="sk-lf-shopharness",
        host="http://localhost:3000",
    )


def run_agent_on_ticket(ticket_content: str) -> str:
    """Write ticket to temp file, invoke step 07 agent as subprocess, return response.

    Subprocess approach keeps Langfuse SDK + Agent SDK + asyncio loops isolated
    per item — avoids state contamination across experiment items.
    """
    import tempfile
    import subprocess

    with tempfile.NamedTemporaryFile(mode="w", suffix=".md", delete=False) as f:
        f.write(ticket_content)
        ticket_path = f.name

    try:
        result = subprocess.run(
            [
                "uv", "run", "python",
                str(Path(__file__).parent / "agent.py"),
                ticket_path,
            ],
            capture_output=True,
            text=True,
            timeout=120,
            cwd=str(PROJECT_ROOT),
        )
        # Extract agent response from stdout
        # Look for "AGENT RESPONSE:" marker
        stdout = result.stdout
        if "AGENT RESPONSE:" in stdout:
            response = stdout.split("AGENT RESPONSE:", 1)[1]
            # Strip everything after the next "==" separator (compare-with-step section)
            if "=" * 10 in response:
                response = response.split("=" * 10, 1)[0]
            return response.strip()
        return stdout.strip()[-2000:]  # Last 2KB if no marker found
    finally:
        os.unlink(ticket_path)


def task(*, item) -> str:
    """Experiment task: run the agent on a dataset item, return response."""
    ticket_content = item.input if isinstance(item.input, str) else str(item.input)
    print(f"  [{item.metadata.get('ticket_file', '?')}] running agent...")
    response = run_agent_on_ticket(ticket_content)
    print(f"  [{item.metadata.get('ticket_file', '?')}] done ({len(response)} chars)")
    return response


def main():
    parser = argparse.ArgumentParser(description="Run support-tickets dataset experiment")
    parser.add_argument(
        "--run-name",
        default=f"run-{datetime.now().strftime('%Y%m%d-%H%M%S')}",
        help="Name for this experiment run",
    )
    parser.add_argument(
        "--description",
        default="Agent regression run via setup-experiment.py",
        help="Description for this run",
    )
    args = parser.parse_args()

    print("=" * 60)
    print(f"Running experiment: {args.run_name}")
    print(f"Dataset: {DATASET_NAME}")
    print("=" * 60)

    langfuse = get_langfuse()

    # Fetch dataset
    dataset = langfuse.get_dataset(DATASET_NAME)
    items = list(dataset.items)
    print(f"\nDataset has {len(items)} items.\n")

    # Run experiment — task() runs on each item, traces auto-link to run
    result = langfuse.run_experiment(
        name=DATASET_NAME,
        run_name=args.run_name,
        description=args.description,
        data=items,
        task=task,
        evaluators=[],  # UI evaluators auto-score traces. No inline evaluators here.
        max_concurrency=1,  # Sequential — agent uses MCP subprocess, can't run parallel safely
    )

    print(f"\n{'=' * 60}")
    print(f"Run complete.")
    print(f"View at: http://localhost:3000/project/support-agent/datasets")
    print(f"Run name: {args.run_name}")
    print(f"{'=' * 60}\n")
    print("UI evaluators score traces async. Wait ~30s, refresh dataset run page,")
    print("see scores per ticket. Compare across runs for regression detection.")


if __name__ == "__main__":
    main()
