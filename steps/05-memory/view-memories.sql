-- View all memories for a specific customer
-- Copy and paste this into pgAdmin Query Tool (Tools > Query Tool)
-- Change CUST-556 to any customer ID

SELECT
  payload->>'user_id' AS customer,
  payload->>'data' AS memory,
  payload->>'created_at' AS created_at
FROM public.memories
WHERE payload->>'user_id' = 'CUST-556'
ORDER BY payload->>'created_at';

-- View all memories across all customers
-- SELECT
--   payload->>'user_id' AS customer,
--   payload->>'data' AS memory,
--   payload->>'created_at' AS created_at
-- FROM public.memories
-- ORDER BY payload->>'user_id', payload->>'created_at';
