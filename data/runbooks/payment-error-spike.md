# Payment error spike

Service: payment-api
Symptoms: rising payment decline rate, elevated timeout volume, dependency errors from PSP connector

## Safe first actions
- Check connector health and regional imbalance.
- Disable retry storm behavior if duplicate requests are amplifying load.
- Place the newest connector release under review.

## Approval conditions
Human approval is required for credential rotation, provider routing changes, or disabling fraud checks.

## Rollback notes
- Roll back connector changes before rotating secrets.
- Validate payment authorization success rate and idempotency behavior.
