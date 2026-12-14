# Privacy documentation

## Data collected

AgentOS collects and stores:
- Account information (email, name, organization).
- Agent credentials (API key hashes only — never plaintext).
- Execution inputs, outputs, errors, and receipts.
- Audit events (actor, action, resource, outcome, timestamp, IP, user agent).
- Usage metrics (feature usage, API call counts).

## Data retention

- Execution receipts: `RECEIPT_RETENTION_DAYS` (default 90 days).
- Audit events: retained indefinitely (immutable log).
- Account data: retained until account deletion.

## Data deletion

To request deletion of your account and data, contact `{{ LEGAL_EMAIL }}`. Deletion is subject to legal retention obligations for audit records.

## Third parties

No personal data is sold. Subprocessors (e.g., hosting) are listed in `legal/SUBPROCESSORS.md` (template).

## Jurisdiction

Data may be processed in multiple countries. Contact legal for details on transfer mechanisms.

## Disclaimer

This document is a draft, not legal advice. It does not constitute a claim of GDPR, CCPA, or any other regulatory compliance.
