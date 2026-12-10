"""Marketplace and supplier integrations (Phase 2).

Every provider implements the same adapter interface in
app.integrations.base. Adapters talk to their provider through a
transport object, so the same code runs against the real API in
production and against a fake transport in tests. See
docs/decisions/0003-integration-transport-and-stub-verification.md.
"""
