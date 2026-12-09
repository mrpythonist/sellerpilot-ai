# Contributing to SellerPilot AI

Version: 0.1

Thank you for reading this before changing anything. This project is built phase by phase, version by version, from a checklist. Small, verified changes are welcome. Large, unverified changes are not.

## Before you start

1. Read `README.md`, `ARCHITECTURE.md`, `DATABASE.md`, `API.md`, and `SECURITY.md`.
2. Read `PROJECT_STATUS.md` and `ROADMAP.md` to see what version is current and what is next.
3. Read the existing code before modifying anything. Check the architecture and dependencies first.
4. Check the master checklist in the project goal workspace to see which items are already done and which are next. Do not start a later version before the current version is complete.

## How work is organised

- Work is done in versions, in order: v0.1, v0.2, v0.3, and so on to v1.5.
- Do not skip phases. Do not mark a checklist item complete without evidence.
- At the end of each version: run the test suite, fix critical bugs, update documentation, update the version checklist, and produce a completion report.
- A feature is complete only when backend implementation exists, frontend integration works where required, database persistence works, input validation exists, authorization is enforced, error handling exists, relevant automated tests pass, documentation is updated, and logs and monitoring are available where appropriate.
- Real integration behaviour must be verified, or its unavailable status must be explicitly documented.

## Making a change

1. Make one small change at a time. Do not mix a feature, a refactor, and a fix in one change.
2. Preserve existing working functionality. Do not overwrite unrelated changes.
3. Write tests alongside the feature. Run the relevant tests before marking a phase complete.
4. Keep database migrations version controlled with Alembic. No manual schema changes.
5. Maintain environment variable documentation. If you add a variable, add it to `.env.example` with a placeholder value.
6. Add observability to background workflows: structured logs, correlation ids, and error handling.
7. Document architectural decisions in `docs/decisions/` as a short record: context, decision, consequences.

## Code style

- Frontend: TypeScript, strict mode, no `any` without a reason recorded in a comment.
- Backend: Python, type hints on public functions, Pydantic for validation, SQLAlchemy for data access.
- Formatting and linting: the exact tools and commands are set in v0.2 and recorded here. Until then, match the style of the existing code.
- Names: plain, descriptive names. No clever abbreviations that a new contributor cannot read.
- Comments: explain why, not what. The code should show what it does.

## Honesty rules

These rules are not optional.

- Never use mock data as real production functionality. Clearly distinguish implemented, simulated, and unavailable integrations.
- Never invent metrics, customers, revenue, sales, or profit figures.
- Never claim exact seven day sold data where the APIs used do not provide it.
- Profit figures are deterministic only. A language model must not invent a profit figure.
- Every dashboard metric must come from real stored data.
- No scraping, browser automation, cookie extraction, session hijacking, or proxy rotation.
- Official APIs only, with CSV import or manual workflows where an API does not support an operation.
- No listing, order, refund, or purchase action without the required authorization and, where required, approval.
- Plain human developer to developer writing. No em dashes and no marketing phrases. No invented numbers or stats.

## Pull requests

Pull requests are opened by the repository owner, not by this agent. If you are contributing code locally, prepare your change as a clean branch with:

- A short description of what changed and why.
- The checklist items it covers.
- The tests you ran and their results.
- The documentation you updated.
- The limits you found, including integrations that are unavailable or unverified.

Do not mark incomplete work complete in a pull request description.

## Reporting a bug

Include:

- Version and commit.
- Steps to reproduce.
- Expected behaviour and actual behaviour.
- Logs or error codes, with secrets removed.
- Organization and store ids only if they are needed and the report is private. Never post tokens, passwords, or full customer data in a public issue.

## Reporting a security issue

Do not open a public issue for a security problem. See `SECURITY.md` section 14. Report it privately to the repository owner.

## License

No license file is present in v0.1. Do not assume a license. A license is added before any public release or open source distribution.
