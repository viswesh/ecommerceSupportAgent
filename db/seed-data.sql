-- ShopHarness Seed Data
-- Fake e-commerce company selling electronics and accessories

-- Products
CREATE TABLE IF NOT EXISTS products (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    price REAL NOT NULL,
    warranty_months INTEGER DEFAULT 12,
    description TEXT
);

INSERT INTO products VALUES ('PROD-001', 'X500 Wireless Headphones', 'audio', 79.99, 24, 'Premium wireless headphones with noise cancellation');
INSERT INTO products VALUES ('PROD-002', 'Z200 Bluetooth Speaker', 'audio', 49.99, 12, 'Portable bluetooth speaker with 12-hour battery');
INSERT INTO products VALUES ('PROD-003', 'UltraCharge Pro Cable', 'accessories', 29.99, 6, 'Fast charging USB-C cable, 2 meters');
INSERT INTO products VALUES ('PROD-004', 'TechPad Wireless Charger', 'accessories', 39.99, 12, 'Qi wireless charging pad, 15W fast charge');
INSERT INTO products VALUES ('PROD-005', 'ClearView Monitor Stand', 'accessories', 59.99, 12, 'Adjustable aluminum monitor stand with USB hub');
INSERT INTO products VALUES ('PROD-006', 'KeyFlow Mechanical Keyboard', 'peripherals', 129.99, 24, 'Mechanical keyboard with hot-swappable switches');
INSERT INTO products VALUES ('PROD-007', 'PixelTrack Gaming Mouse', 'peripherals', 69.99, 18, 'Ergonomic gaming mouse, 25K DPI sensor');
INSERT INTO products VALUES ('PROD-008', 'StreamCam HD Webcam', 'peripherals', 89.99, 12, 'Full HD webcam with auto-focus and ring light');

-- Customers
CREATE TABLE IF NOT EXISTS customers (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL,
    phone TEXT,
    created_at TEXT NOT NULL,
    subscription_tier TEXT DEFAULT NULL,
    subscription_status TEXT DEFAULT NULL,
    preferred_contact TEXT DEFAULT 'email',
    notes TEXT
);

INSERT INTO customers VALUES ('CUST-142', 'Sarah Chen', 'sarah.chen@email.com', '+1-555-0142', '2025-06-15', 'premium', 'active', 'email', 'Long-time customer, prefers email communication');
INSERT INTO customers VALUES ('CUST-287', 'James Wilson', 'j.wilson@email.com', '+1-555-0287', '2025-09-22', NULL, NULL, 'chat', 'First-time buyer');
INSERT INTO customers VALUES ('CUST-103', 'Maria Garcia', 'maria.g@email.com', '+1-555-0103', '2024-11-03', 'basic', 'active', 'email', NULL);
INSERT INTO customers VALUES ('CUST-419', 'Alex Thompson', 'alex.t@email.com', '+1-555-0419', '2025-01-10', 'premium', 'cancelled', 'phone', 'Cancelled subscription after billing dispute');
INSERT INTO customers VALUES ('CUST-556', 'Priya Patel', 'priya.p@email.com', '+1-555-0556', '2025-03-18', 'basic', 'active', 'chat', NULL);

-- Orders
CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    product_id TEXT NOT NULL,
    quantity INTEGER DEFAULT 1,
    total REAL NOT NULL,
    status TEXT NOT NULL,
    ordered_at TEXT NOT NULL,
    shipped_at TEXT,
    delivered_at TEXT,
    refunded REAL DEFAULT 0,
    refund_reason TEXT,
    FOREIGN KEY (customer_id) REFERENCES customers(id),
    FOREIGN KEY (product_id) REFERENCES products(id)
);

INSERT INTO orders VALUES ('ORD-1203', 'CUST-142', 'PROD-003', 1, 29.99, 'delivered', '2026-03-10', '2026-03-11', '2026-03-14', 0, NULL);
INSERT INTO orders VALUES ('ORD-1204', 'CUST-142', 'PROD-001', 1, 79.99, 'delivered', '2026-02-20', '2026-02-21', '2026-02-24', 0, NULL);
INSERT INTO orders VALUES ('ORD-1847', 'CUST-287', 'PROD-006', 1, 129.99, 'shipped', '2026-03-25', '2026-03-26', NULL, 0, NULL);
INSERT INTO orders VALUES ('ORD-1456', 'CUST-103', 'PROD-006', 1, 899.99, 'delivered', '2026-03-01', '2026-03-02', '2026-03-05', 0, NULL);
INSERT INTO orders VALUES ('ORD-1500', 'CUST-419', 'PROD-002', 2, 99.98, 'delivered', '2026-03-08', '2026-03-09', '2026-03-12', 0, NULL);
INSERT INTO orders VALUES ('ORD-1501', 'CUST-419', 'PROD-004', 1, 39.99, 'delivered', '2026-02-15', '2026-02-16', '2026-02-19', 39.99, 'Item arrived damaged');
INSERT INTO orders VALUES ('ORD-1600', 'CUST-556', 'PROD-007', 1, 69.99, 'processing', '2026-03-27', NULL, NULL, 0, NULL);

-- Support tickets (history for memory demo)
CREATE TABLE IF NOT EXISTS support_tickets (
    id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    subject TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    resolved_at TEXT,
    resolution TEXT,
    agent_type TEXT DEFAULT 'human',
    FOREIGN KEY (customer_id) REFERENCES customers(id)
);

INSERT INTO support_tickets VALUES ('TKT-001', 'CUST-142', 'Delivery delay on ORD-1203', 'resolved', '2026-03-15', '2026-03-15', 'Provided tracking update, package in transit', 'human');
INSERT INTO support_tickets VALUES ('TKT-002', 'CUST-142', 'Cable arrived damaged', 'resolved', '2026-03-16', '2026-03-16', 'Offered replacement, customer wants refund instead', 'human');
INSERT INTO support_tickets VALUES ('TKT-003', 'CUST-419', 'Billing dispute on subscription', 'resolved', '2026-02-28', '2026-03-01', 'Refunded last month, customer cancelled subscription', 'human');
INSERT INTO support_tickets VALUES ('TKT-004', 'CUST-103', 'Keyboard not working after 2 weeks', 'open', '2026-03-20', NULL, NULL, NULL);

-- Subscriptions
CREATE TABLE IF NOT EXISTS subscriptions (
    id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    tier TEXT NOT NULL,
    price_monthly REAL NOT NULL,
    status TEXT NOT NULL,
    started_at TEXT NOT NULL,
    cancelled_at TEXT,
    cancel_reason TEXT,
    FOREIGN KEY (customer_id) REFERENCES customers(id)
);

INSERT INTO subscriptions VALUES ('SUB-001', 'CUST-142', 'premium', 14.99, 'active', '2025-06-15', NULL, NULL);
INSERT INTO subscriptions VALUES ('SUB-002', 'CUST-103', 'basic', 4.99, 'active', '2024-11-03', NULL, NULL);
INSERT INTO subscriptions VALUES ('SUB-003', 'CUST-419', 'premium', 14.99, 'cancelled', '2025-01-10', '2026-03-01', 'Billing dispute, refunded last month');
INSERT INTO subscriptions VALUES ('SUB-004', 'CUST-556', 'basic', 4.99, 'active', '2025-03-18', NULL, NULL);

-- Refunds ledger (for idempotency tracking)
CREATE TABLE IF NOT EXISTS refunds (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id TEXT NOT NULL,
    amount REAL NOT NULL,
    reason TEXT NOT NULL,
    idempotency_key TEXT UNIQUE,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (order_id) REFERENCES orders(id)
);
