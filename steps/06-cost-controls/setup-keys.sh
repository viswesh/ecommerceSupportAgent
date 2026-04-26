#!/bin/bash
# Create teams and virtual keys for the cost controls experiments.
#
# This simulates how an infra team provisions access for different teams.
# Each team has a budget, allowed models, and gets a virtual key.
#
# Usage: bash steps/06-cost-controls/setup-keys.sh

set -euo pipefail

LITELLM_URL="http://localhost:4000"
MASTER_KEY="sk-shopharness-workshop"

echo "Setting up ShopHarness support teams..."
echo ""

# Step 1: Create teams
echo "--- Creating teams ---"

curl -s "$LITELLM_URL/team/new" \
  -H "Authorization: Bearer $MASTER_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "team_id": "premium-support",
    "team_alias": "Premium Support",
    "max_budget": 1.0,
    "budget_duration": "1d",
    "models": ["claude-sonnet-4-20250514", "claude-sonnet-4-6", "claude-haiku-4-5"]
  }' > /dev/null 2>&1
echo "  Premium Support team: \$1.00/day, Sonnet + Haiku"

curl -s "$LITELLM_URL/team/new" \
  -H "Authorization: Bearer $MASTER_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "team_id": "basic-support",
    "team_alias": "Basic Support",
    "max_budget": 0.10,
    "budget_duration": "1d",
    "models": ["claude-haiku-4-5"]
  }' > /dev/null 2>&1
echo "  Basic Support team: \$0.10/day, Haiku only"
echo ""

# Step 2: Create virtual keys for each team
echo "--- Creating virtual keys ---"

PREMIUM_KEY=$(curl -s "$LITELLM_URL/key/generate" \
  -H "Authorization: Bearer $MASTER_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "team_id": "premium-support",
    "metadata": {"team": "premium-support"}
  }' | python3 -c "import sys,json; print(json.load(sys.stdin).get('key','ERROR'))" 2>/dev/null)

echo "  Premium key: $PREMIUM_KEY"

BASIC_KEY=$(curl -s "$LITELLM_URL/key/generate" \
  -H "Authorization: Bearer $MASTER_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "team_id": "basic-support",
    "metadata": {"team": "basic-support"}
  }' | python3 -c "import sys,json; print(json.load(sys.stdin).get('key','ERROR'))" 2>/dev/null)

echo "  Basic key:   $BASIC_KEY"
echo ""

echo "=== Use these keys in the experiments ==="
echo ""
echo "Premium support (Sonnet + Haiku, \$1.00/day):"
echo "  export LITELLM_VIRTUAL_KEY=$PREMIUM_KEY"
echo ""
echo "Basic support (Haiku only, \$0.10/day):"
echo "  export LITELLM_VIRTUAL_KEY=$BASIC_KEY"
echo ""
echo "Then run: uv run python steps/06-cost-controls/agent.py tickets/ticket-01-order-status.md"
