# SellerPilot AI API

Version: 1.1.2
Status: Conventions plus the implemented v0.2 to v1.1.2 endpoints: health, auth, organizations, members, stores, integrations and webhooks, products, research, listings with quality scores and drafts, inventory, profit, suppliers, orders with exceptions, customer support, agents, decisions and approvals, permissions with emergency stop, automation with workflows, rules, events, and purchase orders, and dashboard. The remaining endpoints in section 3 are planned, not built.

Base URL in development: `http://localhost:8000`
Base path: `/api/v1`
Health endpoints are outside the versioned path: `/health` and `/health/ready`.

## 1. Conventions

### 1.1 Format

- JSON only for request and response bodies.
- Content type: `application/json`.
- Dates: UTC, ISO 8601, for example `2026-12-09T06:00:00Z`.
- Money: stored and returned in integer minor units with a currency code, for example `{"amount_minor": 1999, "currency_code": "USD"}`. Settled in v0.2, see docs/decisions/0002-money-minor-units.md. No decimal money representation is used anywhere in the API.
- IDs: UUID strings.
- Language: English field names, lower snake case for JSON fields, for example `organization_id`, `created_at`.

### 1.2 Versioning

- Version is in the path: `/api/v1`.
- Breaking changes get a new version, for example `/api/v2`. Non breaking additions, such as a new optional field, stay in the same version.
- Old versions are supported for at least one version after the new version is released, unless a security issue forces an earlier removal. Removal is announced in the changelog.

### 1.3 Authentication

- Auth header: `Authorization: Bearer <access_token>`.
- Access tokens are short lived JWTs. Refresh tokens are rotating and stored hashed.
- Unauthenticated requests return `401` with code `unauthorized`.
- Requests from a user who is authenticated but not allowed to do the action return `403` with code `forbidden`.
- The organization is taken from the authenticated session and membership. The client does not choose the organization by sending an id in the body as the authority. List endpoints are scoped to the caller's organizations.
- Server to server API keys are planned in v0.3. They are not in v0.1 or v0.2.

### 1.4 Pagination

List endpoints accept:

- `limit`: default 20, maximum 100.
- `cursor`: opaque cursor for the next page, or `offset` where cursor pagination is not practical. The choice per endpoint is recorded in its section in a later version. Do not mix cursor and offset on the same endpoint.

List responses use this shape:

```json
{
  "data": [],
  "pagination": {
    "limit": 20,
    "next_cursor": "opaque-cursor-or-null",
    "total": 0
  }
}
```

`total` is the count for the current filter, not the count for the whole table.

### 1.5 Errors

Error responses use this shape:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Human readable message.",
    "details": {
      "field": "What is wrong with this field."
    }
  }
}
```

Stable error codes:

- `unauthorized`: missing or invalid token.
- `forbidden`: authenticated but not allowed.
- `not_found`: the resource does not exist, or the caller cannot see it. Do not reveal whether a resource exists in another organization.
- `validation_error`: input failed validation. Details name the field.
- `conflict`: the request conflicts with current state, for example a duplicate.
- `rate_limited`: too many requests. Response includes a retry hint.
- `unprocessable`: the request is valid but cannot be carried out, for example a calculation with missing inputs.
- `internal_error`: unexpected server error. No stack trace is returned.

Validation errors return `422` for Pydantic validation, or `400` for a business validation error, decided per endpoint in v0.2 and recorded here. The error code is the same either way.

### 1.6 Idempotency

- POST endpoints that change state accept an `Idempotency-Key` header.
- The server stores the key, the request fingerprint, and the result for 24 hours.
- A retry with the same key and the same request returns the stored result with the same status code, instead of repeating the action.
- A retry with the same key and a different request returns `409` with code `conflict`.
- Idempotency keys are scoped to the organization and the endpoint.

### 1.7 Rate limiting

- Limits are per organization and per user.
- Exceeding a limit returns `429` with code `rate_limited` and a `Retry-After` header.
- Rate limit errors are not treated as data errors in sync or agent runs. They trigger backoff and retry.

### 1.8 Webhooks from marketplaces

- Webhook endpoints are per provider, for example `/api/v1/webhooks/shopify`, `/api/v1/webhooks/ebay`.
- Every webhook is verified by signature before processing. An unverified webhook is rejected with `401` and logged.
- Verified webhooks are stored raw in `webhooks_received`, then normalised. Duplicate deliveries are deduplicated by event id.
- Webhook processing is asynchronous. The endpoint returns `200` after storing the webhook, not after full processing.

## 2. Health endpoints

`GET /health`

- Liveness check. Returns `200` with `{"status": "ok"}` when the process is running. No database check.

`GET /health/ready`

- Readiness check. Returns `200` with `{"status": "ready"}` when the database and Redis are reachable. Returns `503` when a dependency is down. Returns no business data.

## 3. Planned endpoints

These endpoints are planned for v0.2 onward. They do not exist in v0.1. The list is the contract for implementation. If an endpoint is not built, it is not marked built.

### 3.1 Auth

- `POST /api/v1/auth/register` - register a user. Body: email, password, full name. Returns the user and a message that email verification is required.
- `POST /api/v1/auth/login` - login. Body: email, password. Returns access token, refresh token, and user.
- `POST /api/v1/auth/refresh` - refresh an access token. Body: refresh token. Returns a new access token and a new refresh token.
- `POST /api/v1/auth/logout` - revoke the refresh token.
- `POST /api/v1/auth/verify-email` - verify email with a token.
- `POST /api/v1/auth/request-password-reset` - request a password reset email.
- `POST /api/v1/auth/reset-password` - reset password with a token.
- `GET /api/v1/auth/me` - current user and organizations.
- `PATCH /api/v1/auth/me` - update the current user profile.

### 3.2 Organizations and members

- `POST /api/v1/organizations` - create an organization.
- `GET /api/v1/organizations` - list organizations the user belongs to.
- `GET /api/v1/organizations/{organization_id}` - get one organization.
- `PATCH /api/v1/organizations/{organization_id}` - update an organization. Owner and admin only.
- `GET /api/v1/organizations/{organization_id}/members` - list members.
- `POST /api/v1/organizations/{organization_id}/members` - invite a member.
- `PATCH /api/v1/organizations/{organization_id}/members/{user_id}` - change a member role.
- `DELETE /api/v1/organizations/{organization_id}/members/{user_id}` - remove a member.

### 3.3 Stores

Built in v0.2 to v0.5:

- `POST /api/v1/stores` - create a store record for an organization. Built in v0.2.
- `GET /api/v1/stores` - list connected stores for the organization. Built in v0.2.
- `POST /api/v1/stores/connect/{provider}` - start OAuth for a provider. Returns the authorization URL. Returns 409 when the OAuth app is not configured. Built in v0.4 and v0.5.
- `GET /api/v1/stores/callback/{provider}` - OAuth callback. Handled by the backend, not called directly by the frontend. Exchanges the code, saves encrypted tokens, and redirects to the frontend `/stores` page. Built in v0.5.
- `GET /api/v1/stores/{store_id}` - get a store, with sync status and last synchronisation time. Built in v0.2.
- `POST /api/v1/stores/{store_id}/sync` - queue a sync job. Returns a sync run id. Accepts an `Idempotency-Key` header; replaying a key returns the stored response, and reusing a key for a different request returns 409. Built in v0.4 and v0.5.
- `GET /api/v1/stores/{store_id}/sync-runs` - list sync runs for a store. Built in v0.5.
- `GET /api/v1/stores/{store_id}/diagnostics` - integration diagnostics: connection health, last sync, last error, rate limit state, capability list. Built from stored records only. Built in v0.5.
- `POST /api/v1/stores/{store_id}/disconnect` - disconnect a store. Revokes tokens where the provider supports it, deletes stored credentials, and stops sync. Built in v0.5.
- `DELETE /api/v1/stores/{store_id}` - disconnect a store. Revokes tokens and stops sync. Built in v0.2, extended in v0.5 to also delete stored credentials.

### 3.3a Integrations and webhooks

Built in v0.4 to v0.6:

- `GET /api/v1/integrations/capabilities` - list the integration capability registry with support status per provider and operation. Built in v0.4.
- `POST /api/v1/webhooks/shopify` - Shopify webhook receiver. Verifies the HMAC signature, stores the raw payload, deduplicates by event id, and returns 200. Unverified webhooks return 401 and are not stored. Built in v0.5.
- `GET /api/v1/webhooks/ebay` - eBay webhook challenge-response endpoint. Built in v0.5.
- `POST /api/v1/webhooks/ebay` - eBay webhook receiver. Verifies the verification token, stores the raw payload, and deduplicates by event id. Built in v0.5.
- `POST /api/v1/webhooks/amazon` - returns 404. Amazon SP-API does not support webhooks; EventBridge or SQS is the supported route. Built in v0.6.

### 3.4 Products

Built in v0.7:

- `GET /api/v1/products` - list products, with search and filters for category, brand, status, GTIN, store, supplier, and watchlist, with sort and pagination.
- `GET /api/v1/products/{product_id}` - get a product with variants, images, marketplace and supplier mappings, history, and inventory levels.
- `POST /api/v1/products` - create a product manually. GTIN is validated with a check digit; a duplicate SKU returns 409. Manager role or above.
- `PATCH /api/v1/products/{product_id}` - update a product. Changed fields are recorded in product history. Manager role or above.
- `DELETE /api/v1/products/{product_id}` - soft delete a product. Manager role or above.
- `GET /api/v1/products/{product_id}/duplicates` - duplicate candidates by GTIN, SKU, or title similarity.
- `POST /api/v1/products/{product_id}/merge` - merge a duplicate product into this one, re-pointing its listings, movements, reviews, and variants.
- `POST /api/v1/products/{product_id}/variants` - add a variant.
- `POST /api/v1/products/{product_id}/images` - add an image by URL.
- `POST /api/v1/products/{product_id}/images/upload` - upload an image (5 MB limit). The image is hashed with a deterministic average hash for similarity matching.
- `GET /api/v1/products/{product_id}/images/similar` - images similar to this product's hashed images.
- `GET /api/v1/products/{product_id}/supplier-matches` - supplier matches from stored records, by GTIN, SKU, title, or text similarity.
- `POST /api/v1/products/{product_id}/watchlist` - add a product to the watchlist. Built in v0.7.
- `DELETE /api/v1/products/{product_id}/watchlist` - remove a product from the watchlist. Built in v0.7.
- `POST /api/v1/products/import` - import a CSV of products, inventory, or reviews. Form fields: `import_type`, `store_id` (inventory only), `file`. 5,000 row and 1 MB limits, per-row validation. Built in v0.7.
- `GET /api/v1/products/listings` and `GET /api/v1/products/orders` - read-only lists of synced listings and orders. Built in v0.5.

### 3.5 Product research

Built in v0.7. Research is computed from stored data only: synced orders and listings, imported reviews, supplier records, profit calculations, and inventory levels. A dimension with no data is null and listed in missing data, never guessed.

- `POST /api/v1/research/runs` - start a research run. Body: category, provider, store id, product ids. Returns a run id and results count. Operator role or above.
- `GET /api/v1/research/runs/{run_id}` - get a research run with its results.
- `GET /api/v1/research/results` - list research results, ranked by total score, with filters for run id and product id.
- `GET /api/v1/research/results/{result_id}` - get one result with its explainable ranking, dimension scores, evidence, sources, and missing data.
- `GET /api/v1/research/rankings` - list rankings for the latest completed run, or for a run id.
- `GET /api/v1/research/trends` - category trends from the organization's own stored listings and orders. Labelled as not a live marketplace feed.

### 3.6 Listings

Built in v1.0.3, with quality scores and drafts. The read-only sync path was built in v0.5. Publishing an approved draft calls the adapter `publish_listing_draft` method; no adapter supports it yet, so an approved publish attempt is recorded as not supported with the draft marked `publish_failed`.

- `GET /api/v1/listings` - list listings, with filters for store, product, and status.
- `GET /api/v1/listings/{listing_id}` - get a listing with its quality score.
- `GET /api/v1/listings/{listing_id}/quality` - get or compute the quality score for a listing.
- `GET /api/v1/listings/{listing_id}/drafts` - list drafts for a listing.
- `POST /api/v1/listings/{listing_id}/drafts` - create a draft, manually or from an agent run.
- `GET /api/v1/drafts` - list all drafts for the organization.
- `GET /api/v1/listings/drafts/{draft_id}` - get a draft with before and after comparison.
- `POST /api/v1/listings/drafts/{draft_id}/approve` - approve a draft.
- `POST /api/v1/listings/drafts/{draft_id}/reject` - reject a draft with a reason.
- `POST /api/v1/listings/drafts/{draft_id}/publish` - publish an approved draft through the marketplace API. Returns the publish result and verification status.

### 3.7 Inventory

Built in v0.9. Velocity is computed from orders in the last 30 days; with no orders, velocity and days of inventory are unavailable, never invented.

- `GET /api/v1/inventory` - inventory dashboard data: levels, velocity, days of inventory, stockout risks, overstock, and totals.
- `GET /api/v1/inventory/{product_id}` - inventory detail for a product, with movement history.
- `GET /api/v1/inventory/alerts` - inventory alerts: stockout, overstock, discrepancy.
- `POST /api/v1/inventory/alerts/{alert_id}/resolve` - resolve an alert. Operator role or above.
- `POST /api/v1/inventory/recompute` - recompute alerts idempotently. Operator role or above.
- `GET /api/v1/inventory/reorder-recommendations` - list reorder recommendations.
- `POST /api/v1/inventory/reorder-recommendations` - request reorder recommendations for a product or store. Operator role or above.
- `POST /api/v1/inventory/{product_id}/adjust` - manual stock adjustment, recorded as a movement with reason `adjustment`.

### 3.8 Profit

Built in v0.8. All figures are deterministic, from formula version 1 in `app/intelligence/profit.py`. No language model invents a profit figure.

- `POST /api/v1/profit/calculate` - calculate profit for a product, store, and supplier. Body: selling price, costs, fees, shipping, tax, advertising, return allowance, optional provider for fee rules. Returns gross profit, net contribution, margin, ROI, break even price, minimum selling price, inputs, assumptions, and formula version.
- `GET /api/v1/profit/calculations/{calculation_id}` - get a stored calculation with its inputs, assumptions, and formula.
- `GET /api/v1/profit/history` - profit history, with an optional product id filter.
- `POST /api/v1/profit/simulate` - simulate pricing changes with the same formulas.
- `GET /api/v1/profit/compare` - compare suppliers on profit for a product, sorted by net contribution.
- `GET /api/v1/profit/fee-rules` and `POST /api/v1/profit/fee-rules` - list and create fee rules per provider and fee type.
- `GET /api/v1/profit/tax-config` and `PUT /api/v1/profit/tax-config` - get and set the organization tax configuration.
- `GET /api/v1/profit/currency-rates` and `POST /api/v1/profit/currency-rates` - list and store exchange rates.
- `POST /api/v1/profit/convert` - convert an amount using a stored rate only. No stored rate returns 404; the conversion is never estimated.

### 3.9 Suppliers

- `GET /api/v1/suppliers` - list suppliers. Built in v0.6.
- `POST /api/v1/suppliers` - create a supplier. Built in v0.6.
- `GET /api/v1/suppliers/{supplier_id}` - get a supplier with catalog, price history, availability, and reliability score. Built in v0.6; reliability score built in v0.9.
- `GET /api/v1/suppliers/{supplier_id}/reliability` - get the latest reliability score, computed from the last 90 days of price and availability history. No score below 5 records. Built in v0.9.
- `POST /api/v1/suppliers/{supplier_id}/reliability` - refresh the reliability score and flag discontinued candidates. Built in v0.9.
- `GET /api/v1/suppliers/{supplier_id}/alerts` - list supplier alerts: price increase and decrease, stock out and restored, shipping change, discontinued candidate. Built in v0.9.
- `GET /api/v1/suppliers/{supplier_id}/price-history` - list price history. Built in v0.6.
- `GET /api/v1/suppliers/{supplier_id}/availability-history` - list availability history. Built in v0.6.
- `PATCH /api/v1/suppliers/{supplier_id}` - update a supplier. Built in v0.6.
- `POST /api/v1/suppliers/{supplier_id}/import` - import a CSV catalog, price, or availability file. Built in v0.6. 5,000 row and 1 MB limits, per-row validation.
- `GET /api/v1/suppliers/{supplier_id}/products` - list supplier products. Built in v0.6.
- `GET /api/v1/suppliers/{supplier_id}/imports` - list CSV imports for a supplier. Built in v0.6.
- `POST /api/v1/suppliers/{supplier_id}/map` - map a supplier product to a product, with a confidence value. Built in v0.6.
- `GET /api/v1/suppliers/compare` - compare suppliers for a product, sorted by price. Built in v0.6.

### 3.10 Orders

Built in v1.0.5, with exceptions. The read-only sync path was built in v0.5.

- `GET /api/v1/orders` - list orders, with filters for store, status, and date.
- `GET /api/v1/orders/{order_id}` - get an order with items, tracking, and exceptions.
- `GET /api/v1/orders/exceptions` - list open order exceptions.
- `GET /api/v1/orders/exceptions/{exception_id}` - get an exception with its resolution options.
- `POST /api/v1/orders/exceptions/{exception_id}/resolve` - execute an approved resolution. Requires an approval id where approval is required.
- `POST /api/v1/orders/scan` - scan stored orders for exceptions, idempotently.

### 3.11 Customer support

Built in v1.0.4. Customer message synchronization is not built: no adapter supports syncing customer messages, so conversations exist only from stored data. Sending an approved reply calls the adapter `send_message` method; no adapter supports it yet, so an approved send is recorded as not supported.

- `GET /api/v1/support/conversations` - list conversations, with filters for status and store.
- `GET /api/v1/support/conversations/{conversation_id}` - get a conversation with message history.
- `POST /api/v1/support/conversations/{conversation_id}/draft` - create a reply draft.
- `POST /api/v1/support/conversations/{conversation_id}/send` - send an approved reply through the marketplace messaging API.
- `POST /api/v1/support/conversations/{conversation_id}/escalate` - escalate a conversation to a seller.
- `GET /api/v1/support/templates` - list response templates.
- `POST /api/v1/support/templates` - create a response template.
- `GET /api/v1/support/analytics` - support counts from stored messages only, by status, classification, and direction.

### 3.11a Competitor intelligence

Built in v1.0.2. Review data is recorded as unavailable because no provider returns it through a permitted source.

- `POST /api/v1/competitor-trackings` - create a competitor tracking.
- `GET /api/v1/competitor-trackings` - list competitor trackings.
- `GET /api/v1/competitor-trackings/{tracking_id}` - get a tracking.
- `POST /api/v1/competitor-trackings/{tracking_id}/snapshots` - capture a snapshot from stored listings.
- `GET /api/v1/competitor-trackings/{tracking_id}/snapshots` - list snapshots.
- `GET /api/v1/competitor-trackings/{tracking_id}/changes` - list detected changes.
- `GET /api/v1/competitor-alerts` - list the latest detected changes across enabled trackings.
- `GET /api/v1/competitor-trackings/{tracking_id}/report` - historical report with snapshots, changes, price history, and lowest and highest prices.

### 3.12 Agents

Built in v1.0, with LangGraph orchestration, shared business context, structured decisions, token tracking, timeouts, retries, execution persistence, tracing, human approval interrupts, and failure recovery. No live LLM call has been made; runs use the stub provider until an LLM API key is configured.

- `GET /api/v1/agents` - list registered agents with their description and default permission.
- `GET /api/v1/agents/{agent_name}` - get an agent with its configuration schema.
- `GET /api/v1/agents/{agent_name}/config` - get the organization configuration for an agent.
- `PATCH /api/v1/agents/{agent_name}/config` - update the organization configuration for an agent.
- `POST /api/v1/agents/{agent_name}/runs` - start an agent run. Body: trigger, inputs. Returns a run id.
- `GET /api/v1/agents/runs/{run_id}` - get a run with its steps, tool calls, token use, and status.
- `GET /api/v1/agents/runs` - list runs, with filters for agent, status, and date.
- `GET /api/v1/agents/runs/{run_id}/steps` - list the run steps (LangGraph node trace).
- `GET /api/v1/agents/runs/{run_id}/tool-calls` - list the run tool calls.
- `GET /api/v1/agents/runs/{run_id}/decisions` - list the run decisions.
- `POST /api/v1/agents/runs/{run_id}/retry` - retry a failed or timed out run as a new run with the same inputs.

### 3.13 Decisions and approvals

Built in v1.0. Approving or rejecting an approval resumes the waiting agent run.

- `GET /api/v1/decisions` - list decisions, with filters for agent, status, and date.
- `GET /api/v1/decisions/{decision_id}` - get a decision record with trigger, evidence, sources, analysis, recommendation, confidence, financial impact, risk, required permission, and verification result.
- `GET /api/v1/approvals` - list approvals, with a filter for pending approvals.
- `GET /api/v1/approvals/{approval_id}` - get an approval with its action payload.
- `POST /api/v1/approvals/{approval_id}/approve` - approve an action.
- `POST /api/v1/approvals/{approval_id}/reject` - reject an action with a reason.
- `GET /api/v1/executions` - execution history, with filters for agent, action type, and status.

### 3.14 Permissions

Built in v1.0. Per-agent, per-store, per-action levels with Observe, Recommend, Draft, Approve, and Execute; the most restrictive setting applies. Check order: emergency stop, permission level, spending limit, approval.

- `GET /api/v1/permissions` - list permission settings for the organization.
- `PATCH /api/v1/permissions` - update a permission setting. Owner and admin only.
- `GET /api/v1/permissions/emergency-stop` - get the emergency stop state.
- `POST /api/v1/permissions/emergency-stop` - activate the emergency stop. Owner and admin only.
- `POST /api/v1/permissions/emergency-stop/release` - release the emergency stop. Owner and admin only.

### 3.14a Automation, workflows, and purchase orders

Built in v1.1, v1.1.1, and v1.1.2. Workflows only recommend until a human approves; the permission check runs again at execution time. Workflow approvals have no agent run to resume, so they are decided here, not through the decisions router endpoints. An ordered purchase order is a record inside SellerPilot; no adapter contacts a supplier. An approved publish or price change that no adapter supports is recorded as not supported with the listing unchanged.

- `GET /api/v1/automation/workflows` - list workflow runs with their steps, plus the registered workflow descriptions.
- `GET /api/v1/automation/workflows/{run_id}` - get a workflow run with its steps.
- `POST /api/v1/automation/workflows/run` - start a workflow by name with inputs. Body: workflow_name, trigger, inputs.
- `POST /api/v1/automation/workflows/{run_id}/cancel` - cancel a running or waiting workflow run; a pending approval for it is rejected.
- `GET /api/v1/automation/workflows/{run_id}/verify` - verify a workflow run by re-reading its decision and execution history.
- `GET /api/v1/automation/rules` - list business rules.
- `POST /api/v1/automation/rules` - create a rule. Body: name, trigger_type, condition_json, action_json with a known workflow name.
- `PATCH /api/v1/automation/rules/{rule_id}` - update a rule.
- `DELETE /api/v1/automation/rules/{rule_id}` - delete a rule.
- `GET /api/v1/automation/events` - list stored events.
- `POST /api/v1/automation/events` - record and process an event; matching rules start their workflows. A duplicate event is returned with created false and no new workflow run.
- `POST /api/v1/automation/events/{event_id}/process` - process a stored event that has not been processed yet.
- `GET /api/v1/automation/config` - get automation settings for the organization.
- `PATCH /api/v1/automation/config` - update automation settings (enabled, auto_execute_limit_minor, notify_on_decision).
- `GET /api/v1/automation/purchase-orders` - list purchase orders with their items.
- `GET /api/v1/automation/purchase-orders/{po_id}` - get a purchase order with its items.
- `POST /api/v1/automation/purchase-orders` - create a draft purchase order from a recommendation. Body: product_id, store_id, optional supplier_id, quantity, unit_cost_minor.
- `POST /api/v1/automation/purchase-orders/{po_id}/submit` - submit a draft for approval; creates the decision and approval.
- `POST /api/v1/automation/purchase-orders/{po_id}/receive` - mark an ordered purchase order received; records inventory movements and updates stored levels.
- `POST /api/v1/automation/purchase-orders/{po_id}/cancel` - cancel a draft or pending purchase order.
- `POST /api/v1/automation/approvals/{approval_id}/approve` - approve a workflow approval and execute its action.
- `POST /api/v1/automation/approvals/{approval_id}/reject` - reject a workflow approval with a reason.
- `POST /api/v1/automation/listings/drafts/{draft_id}/rollback` - create a rollback draft restoring the listing's current title and description. No provider supports a rollback endpoint, so the rollback draft must be approved and published like any other change.

### 3.14b Advanced intelligence

Built in v1.4. Forecasting is transparent statistics only: moving average, linear trend, and seasonal naive, computed from stored daily order history. Every forecast stores its method, inputs, 95 percent interval, and confidence; with fewer than 14 days of history the forecast is unavailable with the reason stated. Sentiment is a deterministic lexicon score from stored reviews and messages, not NLP and not a live model. Alerts are persistent and idempotent: a re-scan reuses the open alert instead of raising a duplicate. Planning runs Phase 5 workflows in dependency order; a step waiting for approval pauses the plan. Optimization suggestions are recommendations only and are never applied silently.

- `GET /api/v1/advanced/forecasts/demand?product_id={id}&method={moving_average|linear_trend|seasonal_naive}&horizon_days=7` - demand forecast for a product. Response includes available, method, inputs, forecast_value, lower_bound, upper_bound, confidence, and reason when unavailable.
- `GET /api/v1/advanced/forecasts/inventory?product_id={id}&store_id={id}` - inventory forecast: velocity, days until stockout, stockout date, reorder-by date, or unavailable with reason.
- `GET /api/v1/advanced/forecasts` - list stored forecasts, latest first.
- `GET /api/v1/advanced/trends?product_id={id}&days=30` - trend detection: rising, falling, or stable, with slope and window change.
- `POST /api/v1/advanced/alerts/scan` - scan products for opportunity and demand alerts. Returns only newly raised alerts.
- `GET /api/v1/advanced/alerts` - list advanced alerts, open by default.
- `POST /api/v1/advanced/alerts/{alert_id}/acknowledge` - acknowledge an open alert.
- `POST /api/v1/advanced/alerts/{alert_id}/resolve` - resolve an open alert.
- `GET /api/v1/advanced/supplier-risk?supplier_id={id}` - deterministic supplier risk score with contributing factors, or unavailable when the reliability score is missing.
- `GET /api/v1/advanced/supplier-risk/overview` - risk for every supplier with stored history.
- `GET /api/v1/advanced/sentiment?product_id={id}` - lexicon sentiment from stored reviews and messages; product scoped when a product id is given.
- `GET /api/v1/advanced/returns?days=90` - return pattern detection from stored inventory movements versus sold units.
- `GET /api/v1/advanced/competitor?product_id={id}` - competitor position from the latest two stored snapshots.
- `GET /api/v1/advanced/cross-marketplace?days=30` - per-store and per-product orders, revenue, and price spread from stored data only.
- `GET /api/v1/advanced/performance?days=30` - agent performance from stored runs: success rate, duration, stub token counts, approval outcomes.
- `GET /api/v1/advanced/workflow-optimization?days=30` - workflow analysis with stored optimization suggestions.
- `GET /api/v1/advanced/optimization-suggestions` - list optimization suggestions.
- `POST /api/v1/advanced/optimization-suggestions/{suggestion_id}/dismiss` - dismiss a suggestion.
- `POST /api/v1/advanced/optimization-suggestions/{suggestion_id}/apply` - record that a suggestion was acted on; applying never changes a rule or permission by itself.
- `GET /api/v1/advanced/report?days=30` - advanced report: agent performance, workflow optimization, sentiment, cross-marketplace, trends, decisions, and automation, from stored data only.

### 3.14c Dropshipping

Built in v1.4.1. Monitoring runs on stored supplier history and CSV data only; there is no live supplier API. Supplier switching is approval based: the request creates a persistent Decision and Approval, the permission check runs again at execution time, and only then does the stored mapping change. The supplier intelligence agent's default permission is Recommend, so a switch needs the seller to grant Execute first, exactly as in the Phase 5 switch path.

- `GET /api/v1/dropshipping/products/{product_id}/matches` - product-to-supplier matches with confidence and reliability.
- `GET /api/v1/dropshipping/products/{product_id}/monitoring` - supplier stock, price, and shipping monitoring for mapped suppliers.
- `GET /api/v1/dropshipping/overview` - fulfillment summary and mapped-products overview for the organization.
- `GET /api/v1/dropshipping/fulfillment?days=30` - fulfillment rate, average fulfillment days, and at-risk orders.
- `GET /api/v1/dropshipping/products/{product_id}/alternatives` - matched but unmapped supplier products.
- `GET /api/v1/dropshipping/products/{product_id}/profit-impact?selling_price_minor={n}` - per-supplier net contribution from the deterministic profit module, best supplier first.
- `POST /api/v1/dropshipping/supplier-failure-check` - check mapped suppliers for failure signals; reuses the open alert instead of raising a duplicate.
- `GET /api/v1/dropshipping/switch-requests` - list supplier switch requests.
- `POST /api/v1/dropshipping/switch-requests` - create a switch request. Body: product_id, to_supplier_id, to_supplier_product_id, reason. A second pending request for the same product is rejected.
- `GET /api/v1/dropshipping/switch-requests/{request_id}` - get a switch request.
- `POST /api/v1/dropshipping/switch-requests/{request_id}/approve` - approve the switch and execute the stored mapping change.
- `POST /api/v1/dropshipping/switch-requests/{request_id}/reject` - reject the switch; the mapping is unchanged.

### 3.15 Notifications

- `GET /api/v1/notifications` - list notifications for the organization, with delivery tracking per channel. Query `unread_only=true` for unread only. Response includes `unread_count`.
- `POST /api/v1/notifications/{notification_id}/read` - mark a notification as read.
- `POST /api/v1/notifications/read-all` - mark all notifications for the organization as read.
- `GET /api/v1/notifications/preferences` - get the caller's notification preferences.
- `PATCH /api/v1/notifications/preferences` - update notification preferences (email_enabled, in_app_enabled, daily_summary, weekly_report, critical_alerts, categories_json).

### 3.16 Billing and usage

Billing runs in Stripe test mode only. Plan prices are not set: plans are limits only, invoices total zero minor units, and no charge is ever recorded. With no Stripe key configured, a clearly marked stub provider records the same references locally (stub_cus_..., stub_sub_..., stub_in_..., stub_pi_...). A live Stripe key is refused.

- `GET /api/v1/billing/plans` - the four plans with their configurable limits. price_minor and stripe_price_id are null until Aqib sets a price.
- `GET /api/v1/billing/subscription` - current subscription and effective plan. An organization with no subscription is treated as the starter plan.
- `POST /api/v1/billing/subscriptions` - subscribe to a plan. Body: plan_name, payment_method (test token, for example pm_card_visa). A declined test method returns 402 and leaves the subscription incomplete with a failed payment attempt stored.
- `POST /api/v1/billing/subscriptions/change-plan` - change plan. Upgrades apply at once; downgrades are scheduled for the end of the current period (pending_plan, pending_plan_effective_at).
- `POST /api/v1/billing/subscriptions/cancel` - cancel a subscription. Body: at_period_end (default true).
- `POST /api/v1/billing/subscriptions/reactivate` - undo a scheduled cancellation.
- `GET /api/v1/billing/usage` - usage for the current month against the effective plan limits, counted from stored tables. Storage is reported unavailable: no per-organization storage accounting exists yet.
- `GET /api/v1/billing/invoices` - billing history.
- `POST /api/v1/billing/invoices/generate` - generate an invoice for the current period from metered usage. Amount due is zero until a price is set.
- `GET /api/v1/billing/invoices/{invoice_id}` - get one invoice with its lines.
- `POST /api/v1/billing/invoices/{invoice_id}/pay` - attempt payment for an invoice. A failed attempt returns 402, is stored, and moves the subscription to past_due.
- `GET /api/v1/billing/payment-attempts` - payment attempt history, successful and failed.
- `POST /api/v1/billing/webhooks/stripe` - Stripe webhook endpoint. Verified by Stripe signature for the real provider; the stub provider only runs outside production. Handles invoice.payment_failed, customer.subscription.deleted, and customer.subscription.updated. Not called by the frontend.

Enforcement: creating a store, creating a product, starting an agent run, and starting a workflow are refused with 403 when the plan limit for that metric is reached. Order sync never drops synced data; an orders overage only creates a usage-limit notification.

### 3.16a Launch, onboarding, support, monitoring

Beta and launch tooling (v1.3, v1.3.1). Every figure comes from stored rows only. Plan prices are not set, so the public plans endpoint returns price null with price status not_set.

- `GET /api/v1/launch/plans` - public, no auth. The four plans with descriptions and limits. price_minor is null, price_status is not_set.
- `GET /api/v1/launch/organizations/{organization_id}/onboarding` - onboarding progress: current step and the five steps with status and detail. A step completes only when the stored record behind it exists.
- `POST /api/v1/launch/organizations/{organization_id}/onboarding/advance` - advance onboarding. Body: step, plan_name (optional, only used for the plan step and only when it names a real plan).
- `GET /api/v1/launch/organizations/{organization_id}/metrics` - counts from stored rows only: stores, products, orders, agent runs by status, stub token totals, decisions, pending approvals, open inventory alerts, failed syncs and error log events in the last 24 hours, subscriptions, and the error tracking provider (none by default).
- `GET /api/v1/launch/organizations/{organization_id}/alert-rules` - list alert rules. `POST` the same path creates a rule (manager or above). Body: name, metric (failed_agent_runs, failed_syncs, pending_approvals, error_log_events, token_usage), threshold, severity, channel. `DELETE /api/v1/launch/organizations/{organization_id}/alert-rules/{rule_id}` removes a rule (admin or above).
- `POST /api/v1/launch/organizations/{organization_id}/alert-rules/check` - evaluate enabled rules and notify through the notification engine for each triggered rule. No live monitoring provider is involved.
- `POST /api/v1/launch/organizations/{organization_id}/support-requests` - submit a product support request. Body: subject, category, body. Refund, dispute, and legal categories are escalated at once with high priority and are never auto-answered.
- `GET /api/v1/launch/organizations/{organization_id}/support-requests` - list support requests with replies. `GET .../support-requests/{request_id}` gets one.
- `POST /api/v1/launch/organizations/{organization_id}/support-requests/{request_id}/replies` - reply to a request. Owners and admins reply as staff.
- `POST /api/v1/launch/organizations/{organization_id}/support-requests/{request_id}/status` - set the status (admin or above): open, in_progress, waiting_customer, resolved, escalated, closed.
- `POST /api/v1/launch/organizations/{organization_id}/beta-readiness/run` - generate a beta-readiness report from stored data (admin or above). Rates are null when no data exists. The verdict is not_ready_for_beta while the open gaps remain.
- `GET /api/v1/launch/organizations/{organization_id}/beta-readiness/latest` - the latest beta-readiness report, or null.

### 3.17 Reports

Reports are computed from stored data only. A section with no data is marked unavailable with a reason, never filled with invented figures.

- `GET /api/v1/reports` - list generated reports.
- `POST /api/v1/reports/generate` - generate a report. Body: report_type (daily_summary, weekly_report, profit, inventory, agent_activity, automation), days.
- `GET /api/v1/reports/{report_id}` - get one report with its summary.
- `GET /api/v1/reports/{report_id}/export.csv` - CSV export generated from the stored rows the report summarised.

Scheduled reports run through Celery tasks (`send_daily_summary`, `send_weekly_report`, `generate_periodic_report`). Beat wiring for the schedules is deployment, as in Phases 4 and 5.

### 3.18 Analytics dashboard

- `GET /api/v1/analytics/overview?days=30` - store performance, product performance, profit analytics, inventory analytics, supplier analytics, competitor analytics, order exception analytics, customer support analytics, agent productivity, and financial impact reporting. Every section carries available and reason: a section with no data is unavailable, never invented. Profit figures reuse the stored deterministic profit calculations; financial impact reuses the stored decision values from Phase 5.

### 3.19 Dashboard

- `GET /api/v1/dashboard/overview` - overview data: connected stores, orders monitored, products monitored, active agents, pending approvals, critical alerts, detected opportunities, estimated financial impact, recent agent executions, operational health. Every value comes from stored data. If there is no data, the value is zero or empty, not a sample value.

### 3.20 Enterprise (v1.5)

All endpoints are under `/api/v1/organizations/{organization_id}` and tenant scoped: a caller outside the organization gets 404. No enterprise customer exists.

- Teams: `GET /teams`, `POST /teams` (admin), `GET /teams/{team_id}/members`, `POST /teams/{team_id}/members` (admin, member must already belong to the organization), `DELETE /teams/{team_id}` (admin).
- Custom roles: `GET /custom-roles`, `POST /custom-roles` (admin, unknown permission keys return 400), `PATCH /members/{user_id}/custom-role` (admin), `GET /effective-permissions` (own role plus custom role keys, owner-only keys stripped from non-owners).
- Settings: `GET /settings`, `PATCH /settings` (admin).
- Audit reports: `GET /audit-report?action=&user_id=&result=&days=30&limit=100`, `GET /audit-report/export.csv?days=30` (admin, CSV, capped at 5000 rows).
- Usage limits: `GET /usage-overrides`, `POST /usage-overrides` (admin; effective only on the enterprise plan).
- Integrations: `GET /integration-settings`, `PUT /integration-settings/{provider}` (manager; provider is shopify, ebay, amazon, or supplier).
- Advanced billing: `GET /billing-profile`, `PATCH /billing-profile` (admin), `POST /invoices/{invoice_id}/approve` (admin; a void invoice cannot be approved).
- Support workflows: `GET /sla-policies`, `POST /sla-policies` (admin), `GET /sla-breaches`, `POST /support-requests/{request_id}/assign` (manager with `support.assign`).
- AI cost budgets: `GET /ai-cost-budget`, `PATCH /ai-cost-budget` (admin), `POST /ai-cost-budget/enforce` (admin).
- Retention: `GET /retention-policies`, `POST /retention-policies` (admin), `POST /retention/run` (admin; deletes log rows only).
- Data export and deletion: `POST /data-export` (owner), `GET /data-exports` (admin), `POST /delete` (owner; body `{"confirm": "DELETE", "export_verified": true}`; hard deletes every tenant row and returns the verification result).
- Readiness: `GET /readiness` (verdict, open and closed conditions, monitoring note), `POST /readiness/review` (admin; stores the review with its verdict, which in v1.5 is `no_go`).

Every response carries `x-response-time-ms` (new in v1.5) and `x-correlation-id` headers, plus the security headers from section 1.

## 4. Request and response examples

Register:

```http
POST /api/v1/auth/register
Content-Type: application/json

{
  "email": "seller@example.com",
  "password": "a-strong-password",
  "full_name": "Example Seller"
}
```

Response, `201`:

```json
{
  "data": {
    "id": "00000000-0000-0000-0000-000000000000",
    "email": "seller@example.com",
    "full_name": "Example Seller",
    "email_verified": false
  }
}
```

Calculate profit:

```http
POST /api/v1/profit/calculate
Authorization: Bearer <access_token>
Content-Type: application/json
Idempotency-Key: 00000000-0000-0000-0000-000000000000

{
  "product_id": "00000000-0000-0000-0000-000000000000",
  "store_id": "00000000-0000-0000-0000-000000000000",
  "selling_price_minor": 2999,
  "currency_code": "USD",
  "acquisition_cost_minor": 1200,
  "marketplace_fee_minor": 390,
  "payment_fee_minor": 90,
  "shipping_cost_minor": 350,
  "packaging_cost_minor": 50,
  "return_allowance_minor": 60
}
```

Response, `200`:

```json
{
  "data": {
    "id": "00000000-0000-0000-0000-000000000000",
    "gross_profit_minor": 859,
    "net_contribution_minor": 859,
    "margin_percent": 28.6,
    "formula_version": "1",
    "inputs": {
      "selling_price_minor": 2999,
      "acquisition_cost_minor": 1200,
      "marketplace_fee_minor": 390,
      "payment_fee_minor": 90,
      "shipping_cost_minor": 350,
      "packaging_cost_minor": 50,
      "return_allowance_minor": 60
    }
  }
}
```

The numbers above are an example of the shape only. They are not a real product, a real price, or a real profit claim.

## 5. What is not in v0.1

Built in v0.2 and v0.3: GET /health, GET /health/ready, all endpoints in 3.1 Auth, all endpoints in 3.2 Organizations and members, and GET /api/v1/stores, POST /api/v1/stores, GET /api/v1/stores/{store_id}, DELETE /api/v1/stores/{store_id}. Store OAuth, sync, and diagnostics are v0.4 and v0.5, not built here. Server to server API keys are not built in v0.3; that is a v0.3 follow up. Each endpoint is marked built only when its backend implementation, frontend integration where required, persistence, validation, authorization, error handling, and tests exist.
