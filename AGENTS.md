# Agent instructions

Follow drakeg/madmallard-repository-standards. Use reviewable PRs, update sprint/backlog/release docs, verify badges from manifests and workflows; run tests before claiming results. The web application requires database-backed accounts, client isolation, role-based administration and browser-based first-run owner creation without an operator setup token. Close setup permanently after initialization. Never expose an unclaimed public installation unnecessarily. Keep exports local, never log source values, never commit real data. No public deployment or outreach. Badge maintenance: update README immediately below H1 when stack or workflows change; use dynamic CI/issues/PR links and no invented status.


### Vercel Python runtime
Keep .python-version at 3.14 until Vercel officially supports a newer runtime and a preview passes. Update the CI runtime guard in the same reviewed PR. Docker and the compatibility matrix may use 3.15 independently. Renovate must not modify .python-version.

### Django administration visual standard
Follow the [central mandatory Django admin appearance policy](https://github.com/drakeg/madmallard-repository-standards/blob/main/DEPLOYMENT_PORTABILITY.md#mandatory-django-administration-appearance). Preserve native security and verify responsive pages and deployed static assets; track unverified customer-branding and accessibility gaps.
