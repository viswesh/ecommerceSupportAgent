"""
02-tool-access: MCP server exposing ShopHarness database tools.

This server gives the agent access to real customer, order, and
subscription data. It also enforces a hard permission limit on refunds
that is independent of the prompt policy.

Run standalone for testing:
    uv run python steps/02-tool-access/server.py

In production, the agent spawns this as a subprocess via stdio transport.
"""

import sqlite3
from pathlib import Path
from mcp.server.fastmcp import FastMCP

# --- Configuration ---
REFUND_LIMIT = 200.00  # Hard ceiling. MCP server rejects refunds above this.

# Database path (relative to project root)
PROJECT_ROOT = Path(__file__).parent.parent.parent
DB_PATH = PROJECT_ROOT / "db" / "shopharness.db"

mcp = FastMCP("shopharness")


def get_db() -> sqlite3.Connection:
    """Get a database connection with row factory for dict-like access."""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def format_order(row: sqlite3.Row) -> str:
    """Format an order row as a human-readable string."""
    refunded = row["refunded"] or 0
    lines = [
        f"Order {row['id']}",
        f"  Customer: {row['customer_id']}",
        f"  Product: {row['product_id']} — {row['product_name']}",
        f"  Quantity: {row['quantity']}",
        f"  Total: ${row['total']:.2f}",
        f"  Status: {row['status']}",
        f"  Ordered: {row['ordered_at']}",
    ]
    if row["shipped_at"]:
        lines.append(f"  Shipped: {row['shipped_at']}")
    if row["delivered_at"]:
        lines.append(f"  Delivered: {row['delivered_at']}")
    lines.append(f"  Refunded: ${refunded:.2f}")
    if row["refund_reason"]:
        lines.append(f"  Refund reason: {row['refund_reason']}")
    return "\n".join(lines)


def format_customer(row: sqlite3.Row) -> str:
    """Format a customer row as a human-readable string."""
    lines = [
        f"Customer {row['id']}",
        f"  Name: {row['name']}",
        f"  Email: {row['email']}",
        f"  Phone: {row['phone'] or 'not on file'}",
        f"  Member since: {row['created_at']}",
        f"  Subscription: {row['subscription_tier'] or 'none'} ({row['subscription_status'] or 'n/a'})",
        f"  Preferred contact: {row['preferred_contact']}",
    ]
    if row["notes"]:
        lines.append(f"  Notes: {row['notes']}")
    return "\n".join(lines)


def format_subscription(row: sqlite3.Row) -> str:
    """Format a subscription row as a human-readable string."""
    lines = [
        f"Subscription {row['id']}",
        f"  Customer: {row['customer_id']}",
        f"  Tier: {row['tier']}",
        f"  Monthly price: ${row['price_monthly']:.2f}",
        f"  Status: {row['status']}",
        f"  Started: {row['started_at']}",
    ]
    if row["cancelled_at"]:
        lines.append(f"  Cancelled: {row['cancelled_at']}")
    if row["cancel_reason"]:
        lines.append(f"  Cancel reason: {row['cancel_reason']}")
    return "\n".join(lines)


@mcp.tool()
def lookup_order(order_id: str) -> str:
    """Look up an order by its order ID (format: ORD-XXXX).

    Returns order details including customer ID, product, total, status,
    shipping dates, and refund history. Use this when a customer asks
    about an order or before issuing a refund.
    """
    conn = get_db()
    row = conn.execute(
        """
        SELECT o.*, p.name as product_name
        FROM orders o
        JOIN products p ON o.product_id = p.id
        WHERE o.id = ?
        """,
        (order_id,),
    ).fetchone()
    conn.close()

    if not row:
        return f"Order {order_id} not found. Check the order ID format (ORD-XXXX)."

    return format_order(row)


@mcp.tool()
def lookup_customer(customer_id: str) -> str:
    """Look up a customer by their customer ID (format: CUST-XXX).

    Returns customer name, email, phone, subscription status, and account
    notes. Use this to verify customer identity or check their history.
    """
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM customers WHERE id = ?", (customer_id,)
    ).fetchone()
    conn.close()

    if not row:
        return f"Customer {customer_id} not found. Check the ID format (CUST-XXX)."

    return format_customer(row)


@mcp.tool()
def lookup_customer_by_email(email: str) -> str:
    """Find a customer by their email address.

    Use this when the customer provides an email but no customer ID.
    Returns the same details as lookup_customer.
    """
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM customers WHERE email = ?", (email,)
    ).fetchone()
    conn.close()

    if not row:
        return f"No customer found with email {email}."

    return format_customer(row)


@mcp.tool()
def search_orders_by_customer(customer_id: str) -> str:
    """Get all orders for a customer (format: CUST-XXX).

    Returns a list of orders sorted by date, most recent first.
    Use this to see a customer's full order history.
    """
    conn = get_db()
    rows = conn.execute(
        """
        SELECT o.*, p.name as product_name
        FROM orders o
        JOIN products p ON o.product_id = p.id
        WHERE o.customer_id = ?
        ORDER BY o.ordered_at DESC
        """,
        (customer_id,),
    ).fetchall()
    conn.close()

    if not rows:
        return f"No orders found for customer {customer_id}."

    parts = [f"Orders for {customer_id} ({len(rows)} total):\n"]
    for row in rows:
        parts.append(format_order(row))
    return "\n\n".join(parts)


@mcp.tool()
def lookup_subscription(customer_id: str) -> str:
    """Get subscription details for a customer (format: CUST-XXX).

    Returns subscription tier, monthly price, status, and cancellation
    info if applicable. Use this before cancelling or modifying a subscription.
    """
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM subscriptions WHERE customer_id = ?", (customer_id,)
    ).fetchone()
    conn.close()

    if not row:
        return f"No subscription found for customer {customer_id}."

    return format_subscription(row)
