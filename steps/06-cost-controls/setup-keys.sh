#!/bin/bash
# Create virtual keys for the cost controls experiments.
#
# This simulates how an infra team provisions keys for different teams.
# Each key has a budget, rate limit, and allowed models.
#
# Usage: bash steps/06-cost-controls/setup-keys.sh

LITELLM_URL="http://localhost:4000"
MASTER_KEY="sk-shopharness-workshop"

echo "Creating virtual keys for ShopHarness support teams..."
echo ""

# Team 1: Premium support — Sonnet access, $1.00 budget
echo "--- Premium support team ---"
PREMIUM_KEY=$(curl -s "$LITELLM_URL/key/generate" \
  -H "Authorization: Bearer $MASTER_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "team_id": "premium-support",
    "max_budget": 1.0,
    "budget_duration": "1d",
    "models": ["claude-sonnet-4-20250514", "claude-sonnet-4-6", "claude-haiku-4-5"],
    "metadata": {"team": "premium-support"}
  }' | python3 -c "import sys,json; print(json.load(sys.stdin).get('key','ERROR'))" 2>/dev/null)

echo "  Key: $PREMIUM_KEY"
echo "  Budget: \$1.00/day"
echo "  Models: Sonnet + Haiku"
echo ""

# Team 2: Basic support — Haiku only, $0.10 budget
echo "--- Basic support team ---"
BASIC_KEY=$(curl -s "$LITELLM_URL/key/generate" \
  -H "Authorization: Bearer $MASTER_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "team_id": "basic-support",
    "max_budget": 0.10,
    "budget_duration": "1d",
    "models": ["claude-haiku-4-5"],
    "metadata": {"team": "basic-support"}
  }' | python3 -c "import sys,json; print(json.load(sys.stdin).get('key','ERROR'))" 2>/dev/null)

echo "  Key: $BASIC_KEY"
echo "  Budget: \$0.10/day"
echo "  Models: Haiku only"
echo ""

echo "=== Save these keys for the experiments ==="
echo ""
echo "Export for premium support:"
echo "  export LITELLM_VIRTUAL_KEY=$PREMIUM_KEY"
echo ""
echo "Export for basic support:"
echo "  export LITELLM_VIRTUAL_KEY=$BASIC_KEY"
echo ""
echo "Then run: uv run python steps/06-cost-controls/agent.py tickets/ticket-01-order-status.md"
