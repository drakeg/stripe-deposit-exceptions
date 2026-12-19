# Sprints

## Sprint 1 — reconciliation (core complete)
Acceptance: fictional inputs produce traceable HTML and CSV; test unique/competing candidates, duplicate rows, reuse, late arrival, coverage, malformed inputs and deterministic reruns. Local CLI demo and six tests passed on macOS Python 3.13. Compose build and one-shot run passed; outputs byte-identical to local CLI. Sprint 1 core workflow verified; production-format and safety hardening remains.

## Sprint 2 — client-ready (in progress)
Configurable logo/accent; desktop/narrow/print inspection; pilot scope and timing protocol. No real client data in Git.


Branded report and pilot protocol implemented. Nine tests passed on updated dependencies; desktop/narrow/print renders generated on previous dependency versions. Visual inspection and large-table validation outstanding.

## Pilot hardening — in progress
Optional bank transaction IDs, conservative duplicate handling and neighboring payout competition implemented. Twelve local tests passed and fictional demo generated. Visual/print validation remains outstanding.

Web deployment: Vercel rejected Python 3.15; pin 3.14 for hosted builds and test both versions in CI. Persistent hosted database and live smoke tests outstanding.

Sprint 4 increment: browser review, status filters, both report downloads from a single upload, authentication and client isolation regression tests. Local Python 3.15: 17 tests passed. Hosted verification pending.

Sprint 4: guided client configuration and mapping implemented; existing configuration preserved. Nine Django tests and twelve engine tests pass on Python 3.15 with Django 6.1.4.

First-run owner setup: implemented browser onboarding with atomic singleton initialization, permanent closure, migration of existing admins, and production build migrations. Local regression suite: 27 tests passed.

First-run HTTPS CSRF regression: use same-origin referrer policy, retain CSRF checks, and reject null and cross-origin submissions. All 29 local tests passed.

Admin theme increment: shared application design tokens and branded native Django admin; regression coverage added. Browser visual review pending.

Verification: 19 Django and 12 reconciliation tests passed locally on Python 3.15; collectstatic and diff checks passed.

## Local web pilot increment
Acceptance: opt-in Docker web service, default localhost-only bind, configurable port, persistent database and signing key, migration/static collection at startup, health check, unchanged isolated CLI and Vercel path. CI smoke test covers first-run redirect, setup form, static assets, system check and volume persistence after container replacement. Local Docker runtime unavailable; YAML structural checks passed locally. CI run 50296437006 passed Python 3.14/3.15, Docker startup, first-run redirect, static asset and volume persistence checks.
