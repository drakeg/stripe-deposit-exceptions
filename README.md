# Stripe Deposit Exceptions

[![Python](https://img.shields.io/badge/Python-3.15-blue?logo=python)](https://www.python.org/) [![DuckDB](https://img.shields.io/badge/DuckDB-2.0.1-yellow?logo=duckdb)](https://duckdb.org/) [![Jinja](https://img.shields.io/badge/Jinja-3.1.6-blue?logo=jinja)](https://jinja.palletsprojects.com/) [![Docker](https://img.shields.io/badge/Docker-Compose-blue?logo=docker)](https://docs.docker.com/compose/)

[![CI](https://github.com/drakeg/stripe-deposit-exceptions/actions/workflows/ci.yml/badge.svg)](https://github.com/drakeg/stripe-deposit-exceptions/actions/workflows/ci.yml) [![PRs](https://img.shields.io/github/issues-pr/drakeg/stripe-deposit-exceptions)](https://github.com/drakeg/stripe-deposit-exceptions/pulls)

Local-only prototype for one USD automatic Stripe account and one bank. No ledger posting. Python 3.15: create a venv, install requirements.txt, then run:

```sh
python reconcile.py --stripe demo/stripe.csv --bank demo/bank.csv --config demo/config.json --close 2026-11-30 --out output
```

Or mkdir -p output && docker compose run --rm reconcile (fresh output directory). Outputs are excluded from Git. Keep real exports outside the repo. Configure explicit bank date format, signed major-unit amounts, optional unique transaction ID column, description, declared continuous statement coverage, and USD currency. Stripe itemized export uses automatic_payout_id, automatic_payout_effective_at (UTC), balance_transaction_id, currency, net (signed USD dollars). Export the complete close period plus any neighboring payouts needed to detect competing candidates. Summary totals optionally supplied by payout ID in config, covering all imported payouts. Dates use calendar days; declared bank coverage is an operator assertion, not inferred from transaction activity. A unique candidate is only matched if the full window is covered. CSV record references count the header as 1, not physical lines. Duplicate IDs fail closed. For bank formats without stable IDs, omit id from bank_columns. All records are retained; identical-looking deposits remain competing candidates and are never silently deduplicated. Record numbers are stable for the same unchanged export. Use a new output directory for reruns. Review all results; no accounting decision is automated.

Stripe reference: https://docs.stripe.com/reports/payout-reconciliation. Dependency notices: see licenses directory. Project license not selected; private prototype.


## Branding and pilot

Set firm_name, accent_color (six-digit hex) and optional logo (local PNG relative to configuration) in JSON. See [pilot scope and timing protocol](PILOT.md). Reports embed the logo and require no internet.

Hosted deployment pins Python 3.14 (Vercel supported runtime); CI tests 3.14 and 3.15. Docker retains 3.15. Configure DATABASE_URL and DJANGO_SECRET_KEY before enabling hosted authentication.

Browser review: sign in, choose an assigned client, upload both CSV exports and enter the coverage dates. Filter the resulting payout table and download either report from the same page. Raw exports and generated results are not retained on the server. Interactive reports exceeding 1 MiB combined must use the offline CLI.

Client setup: in Django administration, choose Clients → Add. Assign members, enter exact bank CSV headers, choose date format and credit sign, set matching windows and report branding. No JSON editing required. USD/UTC remains mandatory.

### First-run owner setup
Open the application URL. When no administrator has been created, the login page redirects to /setup/; enter a username, email and password. No setup token or terminal command is required. Registration closes permanently after successful setup. Keep an uninitialized deployment private or under existing hosting access restrictions until the owner claims it; the first visitor who completes setup becomes administrator. Production Vercel builds automatically apply database migrations before collecting static assets; preview databases must be initialized separately and should be isolated from production. The Django application signing secret remains required for hosted session security; it is not a setup token.
