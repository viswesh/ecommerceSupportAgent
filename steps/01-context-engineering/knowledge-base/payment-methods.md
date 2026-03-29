# ShopHarness Payment Methods

## Accepted payment methods

- Visa, Mastercard, American Express, Discover
- PayPal
- Apple Pay
- Google Pay
- ShopHarness gift cards

## Failed payment troubleshooting

If your payment was declined:
1. Verify the card number, expiration date, and CVV
2. Check that the billing address matches your card on file
3. Contact your bank to ensure the transaction was not blocked
4. Try a different payment method

## Payment security

- All transactions are encrypted with TLS 1.3
- We do not store full credit card numbers
- PCI DSS Level 1 compliant
- 3D Secure authentication supported

## Subscription billing

- Subscriptions are billed on the same day each month
- If a payment fails, we retry 3 times over 7 days
- After 3 failed attempts, the subscription is paused (not cancelled)
- Contact support to update payment information and reactivate
