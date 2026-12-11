# Contributing to SellerPilot AI

Version: 1.5

Thank you for reading this before changing anything. The v0.1 to v1.5 build is complete. Small, verified changes are welcome. Large, unverified changes are not.

## Before you start

1. Read `README.md`, `DATABASE.md`, `API.md`, and `SECURITY.md`.
2. Read `docs/launch/production-readiness-review-1.5.md` to see what is done, what is blocked, and why the production verdict is NO-GO.
3. Read the existing code before modifying anything. Check the architecture and dependencies first.
4. New work starts from an issue. Pick one, or open one describing the problem before writing code.

## How work is organised

- Work is done in small, complete changes, one at a time. Do not mix a feature, a refactor, and a fix in one change.
- Do not mark a checklist item complete without evidence.
- A feature is complete only when backend implementation exists, frontend integration works where required, database persistence works, input validation exists, authorization is enforced, error handling exists, relevant automated tests pass, documentation is updated, and logs and monitoring are available where appropriate.
- Real integration behaviour must be verified, or its unavailable status must be explicitly documented.
- Every database change needs an Alembic migration. No manual schema changes.

## Making a change

1. Make one small change at a time.
2. Preserve existing working functionality. Do not overwrite unrelated changes.
3. Write tests alongside the feature. Run the relevant tests before opening a pull request.
4. Keep database migrations version controlled with Alembic.
5. Maintain environment variable documentation. If you add a variable, add it to `.env.example` with a placeholder value.
6. Add observability to background workflows: structured logs, correlation ids, and error handling.
7. Document architectural decisions in `docs/decisions/` as a short record: context, decision, consequences.

## Code style

- Frontend: TypeScript, strict mode, no `any` without a reason recorded in a comment. Lint with ESLint, typecheck with `tsc`.
- Backend: Python, type hints on public functions, Pydantic for validation, SQLAlchemy for data access. Lint and format with Ruff.
- Names: plain, descriptive names. No clever abbreviations that a new contributor cannot read.
- Comments: explain why, not what. The code should show what it does.
- Run `sh scripts/test.sh` before opening a pull request: backend pytest plus frontend typecheck and lint.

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

Open a pull request against `main` with:

- A short description of what changed and why.
- The tests you ran and their results.
- The documentation you updated.
- The limits you found, including integrations that are unavailable or unverified.

Do not mark incomplete work complete in a pull request description.

## Reporting a bug

Use the bug report issue template. Include:

- Version and commit.
- Steps to reproduce.
- Expected behaviour and actual behaviour.
- Logs or error codes, with secrets removed.
- Organization and store ids only if they are needed and the report is private. Never post tokens, passwords, or full customer data in a public issue.

## Reporting a security issue

Do not open a public issue for a security problem. See `SECURITY.md`. Report it privately to the repository owner.

## License

SellerPilot AI is MIT licensed. See `LICENSE`. By contributing, you agree that your contributions will be licensed under the same license.
