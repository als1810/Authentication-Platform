# Project ALS

An adaptive authentication and approval platform that adjusts verification to
contextual risk and records every security decision in a tamper-evident audit trail.

## Repository layout

- `frontend/` — React + Vite + Tailwind user interface
- `backend/` — FastAPI application and domain modules

## Current status

- ✅ Implemented password-based registration and login with TOTP enrollment.
- ✅ Added adaptive risk scoring and approval workflow scaffolding.
- ✅ Added tamper-evident audit ledger with chained event records.
- ✅ Frontend includes login, registration, TOTP QR provisioning, dashboard, and approver console flows.

## Work in progress

- [ ] Fix backend auth API test failures for registration/TOTP flow.
- [ ] Stabilize SQLite-backed user persistence and make tests use in-memory auth by default.
- [ ] Complete frontend submit/login flow integration with backend adaptive auth data.
- [ ] Verify all end-to-end flows and record demo execution notes.

## Development

Detailed setup instructions will be added as the authentication service and
frontend are completed.
