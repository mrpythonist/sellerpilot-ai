# Changelog

All notable changes to SellerPilot AI are recorded here. The format is based on Keep a Changelog. Versions are in order from v0.1 to v1.5, as set in ROADMAP.md.

## [0.1.0] - 2026-12-09

### Added

- Product definition: product scope, target customer personas, seller workflows, all eight agents, agent responsibilities, agent interaction contracts, MVP scope, monetization strategy, marketplace API capabilities and restrictions, and initial customer acquisition strategy.
- Technical architecture: system architecture, multi-tenant architecture, database ERD, API conventions, authentication architecture, agent orchestration architecture, permission architecture, background job architecture, integration architecture, and observability strategy.
- Documentation: README.md, ARCHITECTURE.md, DATABASE.md, API.md, SECURITY.md, CONTRIBUTING.md, CHANGELOG.md, and .env.example.
- Status and roadmap files: PROJECT_STATUS.md and ROADMAP.md.

### Not in this version

- No application code.
- No frontend, backend, database, migration, or test code.
- No live marketplace, supplier, Stripe, LLM, or email integration.
- No Docker files, Docker Compose files, or CI workflow files. Those are built in v0.2, with CI workflow files added by the repository owner through the GitHub web UI.

### Known limitations

- All marketplace capabilities are documented from design, not verified against a real test account. Verification is in v0.5 and v0.6.
- Exact seven day sold data is not claimed, because the APIs used do not provide an exact seven day sold count as a field.
- Customers: 0. Interviews: 0. Paying customers: 0. Pilot sellers: 0.
