# SellerPilot AI Database

Version: 1.2.2
Status: Design, with the v0.2 to v1.2.2 tables implemented. The first migration (0001) creates users, organizations, memberships, tokens, stores, plans, and audit logs. Migration 0002 adds the integration tables. Migration 0003 adds the product, profit, inventory, and supplier intelligence tables. Migration 0004 adds the agent tables. Migration 0005 adds the automation tables. Migration 0006 adds the subscription, billing, notification, and report tables. Later tables are added by later migrations.

Database: PostgreSQL, with pgvector for embeddings. Redis is used for queues and cache, not as a system of record. See README.md for the system overview.

## 1. Principles

- PostgreSQL is the only system of record for business data.
- Every business table has an `organization_id`. Every query for business data includes it.
- Every table has `id` as a UUID, `created_at`, and `updated_at` in UTC.
- Money is stored in integer minor units with a currency code, for example cents with USD, settled in v0.2 and recorded in API.md. Do not mix representations.
- No business data is stored in Redis as the only copy.
- Migrations are version controlled with Alembic. No manual schema changes in production.
- Soft delete or archive is used where deletion must be auditable, for example organizations, stores, products, and approvals. Hard delete is used only for data that must be deleted under a data deletion request, and that deletion is audit logged.
- Embeddings help matching. They do not replace GTIN, SKU, or exact supplier matching, and they do not invent a match.

## 2. Entity relationship diagram

```text
users
  |
  |--< organization_memberships >-- organizations
  |                                    |
  |                                    |--< stores
  |                                    |--< products
  |                                    |--< suppliers
  |                                    |--< customers
  |                                    |--< agent_configs
  |                                    |--< permissions
  |                                    |--< subscriptions
  |                                    |--< usage_records
  |
organizations --< audit_logs
organizations --< notifications
organizations --< decisions
organizations --< approvals
organizations --< agent_runs

stores
  |--< store_credentials (one row per store, encrypted tokens)
  |--< sync_runs
  |--< listings
  |--< inventory_levels
  |--< orders
  |--< integration_logs
  |--< webhooks_received

products
  |--< product_marketplace_mappings
  |--< product_supplier_mappings
  |--< product_variants
  |--< product_images
  |--< product_research_results
  |--< profit_calculations
  |--< inventory_levels

listings
  |--< listing_drafts
  |--< listing_quality_scores

suppliers
  |--< supplier_products
  |--< supplier_prices
  |--< supplier_availability

orders
  |--< order_items
  |--< order_exceptions
  |--< order_messages

customers
  |--< customer_messages
  |--< conversations

agents (registry, not per tenant)
  |--< agent_configs (per organization)
  |--< agent_runs
        |--< agent_run_steps
        |--< agent_tool_calls

decisions
  |--< approvals (one approval per decision that needs one, or none)

subscriptions
  |--< usage_records
  |--< invoices

plans (configuration, not per tenant)
  |--< subscriptions
```

## 3. Tables

This section lists every table planned for the MVP, with its purpose and key columns. Full column types, constraints, and indexes are defined in the Alembic migrations in v0.2 and v0.3. Do not treat this list as a migration.

### 3.1 Auth and organizations

`users`

- `id`, `email` unique, `password_hash`, `full_name`, `email_verified_at`, `last_login_at`, `created_at`, `updated_at`.
- Purpose: seller accounts. Passwords are hashed with Argon2id. Plain passwords are never stored.

`organizations`

- `id`, `name`, `slug` unique, `owner_user_id`, `timezone`, `currency_code`, `created_at`, `updated_at`, `deleted_at`.
- Purpose: the tenant. Every business record belongs to one organization.

`organization_memberships`

- `id`, `organization_id`, `user_id`, `role`, `invited_by_user_id`, `joined_at`, `created_at`, `updated_at`.
- Role values: `owner`, `admin`, `manager`, `operator`, `viewer`. See SECURITY.md for the role model.
- Unique on (`organization_id`, `user_id`).

`password_reset_tokens`

- `id`, `user_id`, `token_hash`, `expires_at`, `used_at`, `created_at`.
- Purpose: password recovery. Tokens are stored hashed, expire, and are single use.

`email_verification_tokens`

- `id`, `user_id`, `token_hash`, `expires_at`, `used_at`, `created_at`.
- Purpose: email verification. Same rules as password reset tokens.

`refresh_tokens`

- `id`, `user_id`, `token_hash`, `expires_at`, `revoked_at`, `created_at`.
- Purpose: rotating refresh tokens. Stored hashed, revocable.

### 3.2 Stores and integrations

`stores`

- `id`, `organization_id`, `provider`, `provider_store_id`, `name`, `url`, `currency_code`, `status`, `last_synced_at`, `last_sync_error`, `created_at`, `updated_at`, `deleted_at`.
- Provider values: `shopify`, `ebay`, `amazon`, `supplier_csv`. More providers are added only through the adapter interface.
- Status values: `connected`, `syncing`, `error`, `needs_reconnection`, `disconnected`.
- Unique on (`organization_id`, `provider`, `provider_store_id`).

`store_credentials`

- `id`, `store_id` unique, `access_token_encrypted`, `refresh_token_encrypted`, `token_expires_at`, `scopes`, `created_at`, `updated_at`.
- Purpose: encrypted OAuth tokens. Tokens are never returned in API responses. Encryption is AES-256-GCM with a key from the environment in v0.2, moving to a managed secret store in production.

`integration_capabilities`

- `id`, `provider`, `provider_version`, `operation`, `support_status`, `notes`, `verified_at`, `verified_by`, `created_at`, `updated_at`.
- Support status values: `supported`, `partial`, `not_supported`, `unverified`.
- Purpose: the capability registry. A capability is not marked supported until tested against a real test account or a documented permitted sandbox.

`sync_runs`

- `id`, `organization_id`, `store_id`, `sync_type`, `status`, `started_at`, `finished_at`, `records_processed`, `records_created`, `records_updated`, `records_failed`, `error_code`, `error_message`, `idempotency_key` unique, `created_at`.
- Sync type values: `products`, `listings`, `inventory`, `orders`, `full`.
- Status values: `queued`, `running`, `completed`, `partial`, `failed`.

`integration_logs`

- `id`, `organization_id`, `store_id`, `provider`, `operation`, `status`, `request_id`, `response_code`, `duration_ms`, `error_code`, `error_message`, `created_at`.
- Purpose: per call log for integration health and debugging. No tokens or full customer data in logs.

`idempotency_keys`

- `id`, `organization_id`, `key`, `request_hash`, `response_json`, `expires_at`, `created_at`.
- Purpose: 24 hour idempotency for sync starts and other write operations. A replayed key returns the stored response; a key reused for a different request returns a conflict. Built in v0.4, migration 0002.

`webhooks_received`

- `id`, `organization_id`, `store_id`, `provider`, `event_id` unique per provider, `event_type`, `payload_raw`, `signature_verified`, `processed_at`, `created_at`.
- Purpose: raw webhook storage before normalisation. Duplicate deliveries are deduplicated by event id.

### 3.3 Products, listings, inventory

`products`

- `id`, `organization_id`, `sku`, `name`, `description`, `brand`, `gtin`, `upc`, `ean`, `category`, `image_url`, `status`, `created_at`, `updated_at`, `deleted_at`.
- Purpose: unified product model across marketplaces and suppliers.
- GTIN, UPC, and EAN are stored where available. Missing values are null, not guessed.
- Unique on (`organization_id`, `sku`) where sku is present.

`product_variants`

- `id`, `organization_id`, `product_id`, `sku`, `name`, `gtin`, `upc`, `ean`, `attributes_json`, `price_minor`, `currency_code`, `image_url`, `status`, `created_at`, `updated_at`.
- Purpose: size, colour, and other variants. Built in v0.7.

`product_images`

- `id`, `organization_id`, `product_id`, `variant_id`, `url`, `file_name`, `average_hash`, `content_hash`, `source`, `position`, `is_primary`, `created_at`.
- Purpose: product images. `average_hash` is a deterministic 8x8 grayscale average hash used for similarity matching. Only URLs from permitted sources are stored. Built in v0.7.

`product_history`

- `id`, `organization_id`, `product_id`, `field_name`, `old_value`, `new_value`, `source`, `reference_id`, `created_at`.
- Source values: `api`, `sync`, `import`. Purpose: append-only change history for a product. Built in v0.7.

`product_reviews`

- `id`, `organization_id`, `product_id`, `source`, `rating`, `title`, `body`, `reviewer`, `reviewed_at`, `created_at`.
- Rating is 1 to 5. Reviews come from CSV import only. Built in v0.7.

`product_marketplace_mappings`

- `id`, `organization_id`, `product_id`, `store_id`, `provider_product_id`, `provider_listing_id`, `created_at`, `updated_at`.
- Unique on (`store_id`, `provider_product_id`).

`product_supplier_mappings`

- `id`, `organization_id`, `product_id`, `supplier_id`, `supplier_product_id`, `match_type`, `match_confidence`, `created_at`, `updated_at`.
- Match type values: `gtin`, `sku`, `title`, `image`, `text`, `manual`.
- Match confidence is a score from 0 to 1 with the reason stored in the research result, not a guessed certainty.

`listings`

- `id`, `organization_id`, `store_id`, `product_id`, `provider_listing_id`, `title`, `description`, `price_minor`, `currency_code`, `quantity`, `status`, `last_synced_at`, `created_at`, `updated_at`.
- Status values: `active`, `inactive`, `sold_out`, `ended`, `unknown`.

`listing_drafts`

- `id`, `organization_id`, `listing_id`, `created_by_user_id`, `agent_run_id`, `title`, `description`, `keywords_json`, `attributes_json`, `status`, `approved_by_user_id`, `approved_at`, `published_at`, `publish_result`, `created_at`, `updated_at`.
- Status values: `draft`, `pending_approval`, `approved`, `rejected`, `published`, `publish_failed`.
- Purpose: listing changes prepared by the Listing Optimization Agent. Nothing is published from a draft without approval.

`listing_quality_scores`

- `id`, `organization_id`, `listing_id`, `score`, `completeness_score`, `issues_json`, `calculated_at`, `created_at`.
- Purpose: before and after comparison. Issues are stored as structured data, not free text only.

`inventory_levels`

- `id`, `organization_id`, `store_id`, `product_id`, `variant_id`, `quantity_on_hand`, `quantity_reserved`, `quantity_available`, `last_synced_at`, `created_at`, `updated_at`.
- Unique on (`store_id`, `product_id`, `variant_id`).

`inventory_movements`

- `id`, `organization_id`, `store_id`, `product_id`, `variant_id`, `quantity_change`, `reason`, `reference_id`, `created_at`.
- Reason values: `sync`, `sale`, `return`, `adjustment`, `purchase`, `correction`.
- Purpose: stock movement history.

### 3.4 Orders and customers

`orders`

- `id`, `organization_id`, `store_id`, `provider_order_id`, `order_number`, `status`, `total_minor`, `currency_code`, `buyer_name`, `ordered_at`, `fulfilled_at`, `tracking_number`, `carrier`, `created_at`, `updated_at`.
- Unique on (`store_id`, `provider_order_id`).
- Buyer PII is stored only where the marketplace API provides it and the seller is authorised to receive it. Amazon PII access requires Amazon approval and is recorded as a restriction.

`order_items`

- `id`, `order_id`, `product_id`, `listing_id`, `sku`, `quantity`, `price_minor`, `currency_code`, `created_at`.

`order_exceptions`

- `id`, `organization_id`, `order_id`, `exception_type`, `severity`, `status`, `details_json`, `detected_at`, `resolved_at`, `resolution`, `created_at`, `updated_at`.
- Exception type values: `payment_issue`, `fulfillment_delay`, `tracking_issue`, `late_delivery_risk`, `supplier_stock_issue`, `cancellation_request`, `failed_fulfillment`.
- Status values: `open`, `in_progress`, `resolved`, `closed_unresolved`.

`customers`

- `id`, `organization_id`, `store_id`, `provider_customer_id`, `name`, `email`, `created_at`, `updated_at`.
- Unique on (`store_id`, `provider_customer_id`).

`conversations`

- `id`, `organization_id`, `store_id`, `customer_id`, `order_id`, `provider_conversation_id`, `status`, `last_message_at`, `created_at`, `updated_at`.
- Status values: `open`, `waiting_seller`, `waiting_customer`, `resolved`, `escalated`.

`customer_messages`

- `id`, `conversation_id`, `direction`, `sender`, `body`, `classification`, `sent_at`, `created_at`.
- Direction values: `inbound`, `outbound`.
- Classification values: `question`, `shipping`, `return`, `refund`, `complaint`, `dispute`, `other`, `unclassified`.

### 3.5 Suppliers

`suppliers`

- `id`, `organization_id`, `name`, `website`, `contact_email`, `status`, `created_at`, `updated_at`, `deleted_at`.
- Status values: `active`, `inactive`, `unverified`.

`supplier_products`

- `id`, `organization_id`, `supplier_id`, `supplier_product_id`, `name`, `sku`, `gtin`, `price_minor`, `currency_code`, `stock_quantity`, `shipping_estimate_days`, `last_checked_at`, `created_at`, `updated_at`.
- Unique on (`supplier_id`, `supplier_product_id`).

`supplier_prices`

- `id`, `organization_id`, `supplier_id`, `supplier_product_id`, `price_minor`, `currency_code`, `recorded_at`, `created_at`.
- Purpose: price history. Every price change is a new row. Old rows are not overwritten.

`supplier_availability`

- `id`, `organization_id`, `supplier_id`, `supplier_product_id`, `in_stock`, `quantity`, `recorded_at`, `created_at`.
- Purpose: availability history.

`supplier_reliability_scores`

- `id`, `organization_id`, `supplier_id`, `score`, `components_json`, `reason`, `records_count`, `calculated_at`, `created_at`.
- Purpose: reliability from recorded history only, over the last 90 days: availability rate 50%, price stability 30%, shipping stability 20%. Fewer than 5 history records means no score, with reason `insufficient_data`. Built in v0.9.

`supplier_alerts`

- `id`, `organization_id`, `supplier_id`, `supplier_product_id`, `alert_type`, `old_value`, `new_value`, `detail`, `status`, `created_at`, `resolved_at`.
- Alert type values: `price_increase`, `price_decrease`, `stock_out`, `stock_restored`, `shipping_change`, `discontinued_candidate`.
- Purpose: price, availability, and shipping changes found during CSV imports, plus discontinued candidates. Built in v0.9.

### 3.6 Profit

`profit_calculations`

- `id`, `organization_id`, `product_id`, `store_id`, `supplier_id`, `selling_price_minor`, `currency_code`, `inputs_json`, `assumptions_json`, `formula_version`, `gross_profit_minor`, `net_contribution_minor`, `total_cost_minor`, `margin_bps`, `roi_bps`, `break_even_price_minor`, `minimum_selling_price_minor`, `calculated_by`, `calculated_at`, `created_at`.
- Purpose: deterministic profit audit trail. Inputs and assumptions are stored with every result, so any figure can be recalculated and checked. Margin and ROI are stored in basis points. Built in v0.8.
- `calculated_by` values: `system`, `user`, `agent`. Never a language model.

`profit_scenarios`

- `id`, `organization_id`, `profit_calculation_id`, `product_id`, `name`, `inputs_json`, `result_json`, `created_at`.
- Purpose: pricing simulations with the same formulas and stored inputs. Built in v0.8.

`fee_rules`

- `id`, `organization_id`, `provider`, `fee_type`, `name`, `percent_bps`, `flat_minor`, `currency_code`, `category`, `active`, `created_at`, `updated_at`.
- Fee type values: `marketplace`, `payment`. No fee rate is seeded. Built in v0.8.

`tax_configs`

- `id`, `organization_id`, `rate_bps`, `applies_to`, `created_at`, `updated_at`.
- One row per organization. Built in v0.8.

`currency_rates`

- `id`, `organization_id`, `from_currency`, `to_currency`, `rate`, `source`, `effective_at`, `created_at`.
- Unique on (`organization_id`, `from_currency`, `to_currency`). Built in v0.8.

### 3.7 Agents, decisions, approvals

Built in v1.0 by migration 0004, which created the `agents`, `agent_configs`, `agent_runs`, `agent_run_steps`, `agent_tool_calls`, `decisions`, `approvals`, and `execution_history` tables and seeded the eight agents, with row level security on the tenant tables in PostgreSQL. The listing draft, order exception, customer, conversation, competitor, and support template tables are also v1.0 tables from the same migration; they are described in sections 3.3, 3.4, and 3.10.

`agents`

- `id`, `name` unique, `version`, `description`, `default_permission`, `config_schema_json`, `created_at`, `updated_at`.
- Purpose: agent registry. Names: `product_research`, `competitor_intelligence`, `listing_optimization`, `inventory_intelligence`, `profit_intelligence`, `supplier_intelligence`, `customer_support`, `order_operations`.

`agent_configs`

- `id`, `organization_id`, `agent_id`, `enabled`, `permission_level`, `schedule`, `model`, `token_budget`, `timeout_seconds`, `retry_limit`, `settings_json`, `created_at`, `updated_at`.
- Unique on (`organization_id`, `agent_id`).

`agent_runs`

- `id`, `organization_id`, `agent_id`, `trigger`, `status`, `correlation_id`, `input_json`, `output_json`, `tokens_used`, `duration_ms`, `error_code`, `error_message`, `started_at`, `finished_at`, `created_at`.
- Status values: `queued`, `running`, `waiting_approval`, `completed`, `failed`, `cancelled`, `timed_out`.
- Trigger values: `schedule`, `webhook`, `event`, `manual`, `agent_handoff`.

`agent_run_steps`

- `id`, `agent_run_id`, `step_name`, `status`, `input_json`, `output_json`, `duration_ms`, `created_at`.
- Purpose: LangGraph node trace. Each step is stored.

`agent_tool_calls`

- `id`, `agent_run_id`, `step_id`, `tool_name`, `input_json`, `output_json`, `duration_ms`, `tokens_used`, `created_at`.
- Purpose: tool call trace.

`decisions`

- `id`, `organization_id`, `agent_run_id`, `trigger`, `evidence_json`, `data_sources_json`, `analysis`, `recommendation`, `confidence`, `confidence_reason`, `estimated_financial_impact_minor`, `financial_impact_calculable`, `risk_assessment`, `required_permission`, `execution_status`, `verification_result`, `created_at`, `updated_at`.
- Execution status values: `pending`, `approved`, `rejected`, `executed`, `failed`, `verified`, `unverified`.

`approvals`

- `id`, `organization_id`, `decision_id`, `action_type`, `action_payload_json`, `requested_by`, `requested_at`, `status`, `decided_by_user_id`, `decided_at`, `decision_reason`, `created_at`, `updated_at`.
- Status values: `pending`, `approved`, `rejected`, `expired`, `cancelled`.
- Action type values: `listing_publish`, `message_send`, `refund`, `cancellation`, `purchase`, `price_change`, `supplier_switch`, `other`.

`execution_history`

- `id`, `organization_id`, `agent_run_id`, `decision_id`, `approval_id`, `action_type`, `status`, `result_json`, `verified`, `verified_at`, `created_at`.
- Purpose: what was executed, what happened, and whether it was verified.

### 3.7a Automation, workflows, and purchase orders

Built in v1.1, v1.1.1, and v1.1.2 by migration 0005, which created the `automation_rules`, `automation_events`, `automation_settings`, `workflow_runs`, `workflow_steps`, `purchase_orders`, and `purchase_order_items` tables, with row level security on the five tenant tables in PostgreSQL. `workflow_steps` and `purchase_order_items` have no organization id of their own; their tenant scope is their parent row.

`automation_rules`

- `id`, `organization_id`, `name` unique per organization, `trigger_type`, `enabled`, `priority`, `condition_json`, `action_json`, `created_at`, `updated_at`.
- Trigger values: `supplier_price_change`, `stock_threshold`, `listing_quality`, `competitor_price_change`, `order_exception`, `schedule`.
- Purpose: a rule starts a workflow when an event matches its condition. Rules never execute a state change.

`automation_events`

- `id`, `organization_id`, `event_type`, `source_type`, `source_id`, `payload_json`, `dedupe_key` unique per organization, `status`, `processed_at`, `error_message`, `created_at`.
- Status values: `pending`, `processed`, `failed`, `skipped`.
- Purpose: stored events that can trigger workflows. The dedupe key stops the same imported event from starting the same workflow twice.

`automation_settings`

- `id`, `organization_id` unique, `enabled`, `auto_execute_limit_minor`, `notify_on_decision`, `created_at`, `updated_at`.
- Purpose: per-organization automation configuration. The auto-execute limit defaults to zero minor units, meaning nothing executes without a human approval.

`workflow_runs`

- `id`, `organization_id`, `workflow_name`, `trigger`, `status`, `correlation_id`, `event_id`, `input_json`, `output_json`, `decision_id`, `error_code`, `error_message`, `started_at`, `finished_at`.
- Status values: `running`, `waiting_approval`, `completed`, `failed`, `rejected`, `cancelled`.
- Purpose: one run of a multi-agent workflow. The correlation id is shared across every delegated agent run.

`workflow_steps`

- `id`, `workflow_run_id`, `step_name`, `agent_name`, `agent_run_id`, `status`, `input_json`, `output_json`, `duration_ms`, `error_message`, `created_at`, `updated_at`.
- Status values: `pending`, `running`, `completed`, `waiting_approval`, `failed`, `skipped`.

`purchase_orders`

- `id`, `organization_id`, `supplier_id`, `store_id`, `status`, `total_minor`, `currency_code`, `approval_id`, `decision_id`, `notes`, `created_by`, `created_at`, `updated_at`.
- Status values: `draft`, `pending_approval`, `approved`, `ordered`, `received`, `cancelled`.
- Purpose: a purchase order prepared by the Inventory Intelligence Agent. An ordered purchase order is a record inside SellerPilot; no adapter contacts a supplier.

`purchase_order_items`

- `id`, `purchase_order_id`, `product_id`, `variant_id`, `quantity`, `unit_cost_minor`, `total_minor`, `created_at`.
- Purpose: one line on a purchase order. Unit cost is the stored supplier price at the time the order was prepared.

### 3.8 Permissions and audit

Built in v1.0 by migration 0004, which created the `permissions` and `emergency_stops` tables, with row level security on the tenant tables in PostgreSQL. `audit_logs` is a v0.3 table; the v1.0 agent actions (`permission_changed`, `approval_granted`, `approval_rejected`, `action_executed`, `emergency_stop_activated`, `emergency_stop_deactivated`) are recorded there.

`permissions`

- `id`, `organization_id`, `agent_id`, `store_id`, `action_type`, `permission_level`, `spending_limit_minor`, `currency_code`, `requires_approval`, `created_at`, `updated_at`.
- Purpose: per agent, per store, per action permissions. The most restrictive setting applies.

`emergency_stops`

- `id`, `organization_id`, `active`, `activated_by_user_id`, `activated_at`, `deactivated_by_user_id`, `deactivated_at`, `reason`, `created_at`.
- Purpose: emergency stop state and history.

`audit_logs`

- `id`, `organization_id`, `user_id`, `agent_id`, `action`, `resource_type`, `resource_id`, `result`, `details_json`, `ip_address`, `created_at`.
- Purpose: append only audit trail. Audit logs are not editable through the API.
- Action values include: `login`, `logout`, `permission_changed`, `approval_granted`, `approval_rejected`, `action_executed`, `emergency_stop_activated`, `emergency_stop_deactivated`, `store_connected`, `store_disconnected`, `token_revoked`, `subscription_changed`.

### 3.9 Billing and usage

`plans`

- `id`, `name` unique, `description`, `limits_json`, `created_at`, `updated_at`.
- Name values: `starter`, `growth`, `professional`, `enterprise`.
- Limits are stored as JSON and are configurable. No plan limit is hardcoded in application code.

`subscriptions`

- `id`, `organization_id` unique, `plan_id`, `status`, `stripe_customer_id`, `stripe_subscription_id`, `provider_mode`, `currency_code`, `current_period_start`, `current_period_end`, `cancel_at_period_end`, `canceled_at`, `pending_plan_id`, `pending_plan_effective_at`, `created_at`, `updated_at`.
- Status values: `trialing`, `active`, `past_due`, `canceled`, `incomplete`, `unpaid`.
- `provider_mode` values: `stripe_test`, `stub`. An organization with no subscription row is treated as the starter plan. Upgrades apply at once; downgrades are scheduled in `pending_plan_id` for `pending_plan_effective_at`.

`usage_records`

- `id`, `organization_id`, `metric`, `period` (YYYY-MM), `quantity`, `recorded_at`, `updated_at`.
- Metric values: `stores`, `products_monitored`, `agent_executions`, `ai_tokens`, `workflow_executions`, `orders_processed`.
- Purpose: auditable usage metering log, written at the point the usage happens. The usage dashboard and enforcement read live counts from the stored business tables as the source of truth.

`invoices`

- `id`, `organization_id`, `subscription_id`, `number` unique per organization, `status`, `amount_due_minor`, `amount_paid_minor`, `currency_code`, `period_start`, `period_end`, `stripe_invoice_id`, `provider_mode`, `lines_json`, `due_at`, `paid_at`, `created_at`, `updated_at`.
- Status values: `draft`, `open`, `paid`, `void`, `uncollectible`.
- Purpose: billing history. With no plan prices set, an invoice totals zero minor units and is recorded paid for zero due; the lines still show the plan and the metered usage for the period.

`payment_attempts`

- `id`, `organization_id`, `invoice_id`, `subscription_id`, `status`, `provider`, `provider_mode`, `provider_ref`, `failure_code`, `failure_message`, `amount_minor`, `currency_code`, `payment_method`, `attempted_at`, `created_at`.
- Status values: `succeeded`, `failed`, `pending`.
- Purpose: every payment attempt is stored, successful or failed. Only a test payment method token is stored, never card details.

### 3.10 Notifications and reports

`notifications`

- `id`, `organization_id`, `user_id` (null means the whole organization), `notification_type`, `severity`, `title`, `body`, `related_type`, `related_id`, `status`, `created_at`, `read_at`.
- Type values: `decision_ready`, `approval_needed`, `payment_failed`, `subscription_changed`, `usage_limit_warning`, `usage_limit_exceeded`, `inventory_alert`, `supplier_price_change`, `competitor_price_change`, `order_exception`, `report_ready`, `agent_completed`, `automation_completed`, `system`.
- Severity values: `info`, `warning`, `critical`. Status values: `unread`, `read`.

`notification_deliveries`

- `id`, `notification_id`, `channel`, `status`, `provider_ref`, `error_message`, `attempted_at`, `delivered_at`, `created_at`.
- Channel values: `in_app`, `email`. Status values: `pending`, `delivered`, `failed`.
- Purpose: delivery tracking. A delivery is marked delivered only when the channel actually accepted the message.

`notification_preferences`

- `id`, `organization_id`, `user_id`, `email_enabled`, `in_app_enabled`, `daily_summary`, `weekly_report`, `critical_alerts`, `categories_json`, `created_at`, `updated_at`.
- One row per user per organization. `categories_json` maps a notification type to false to silence that type on email.

`reports`

- `id`, `organization_id`, `report_type`, `period_start`, `period_end`, `status`, `summary_json`, `generated_by`, `created_at`.
- Type values: `daily_summary`, `weekly_report`, `profit`, `inventory`, `agent_activity`, `automation`. Status values: `generated`, `failed`.
- Purpose: generated reports, computed from stored data only. CSV export is generated on demand from the same stored rows.

`research_runs`

- `id`, `organization_id`, `trigger`, `scope_json`, `status`, `results_count`, `error_message`, `started_at`, `finished_at`, `created_at`.
- Status values: `queued`, `running`, `completed`, `failed`. Built in v0.7.

`product_research_results`

- `id`, `organization_id`, `product_id`, `research_run_id`, `demand_score`, `sales_velocity`, `trend_momentum`, `competition_score`, `supplier_match_score`, `profitability_score`, `risk_score`, `confidence_score`, `total_score`, `data_sources_json`, `missing_data_json`, `dimension_scores_json`, `evidence_json`, `created_at`.
- Purpose: explainable ranking. Each score is stored with its source. Missing data is listed in `missing_data_json`, not hidden. Built in v0.7.

`product_rankings`

- `id`, `organization_id`, `product_id`, `research_run_id`, `research_result_id`, `rank`, `total_score`, `dimension_scores_json`, `confidence_score`, `computed_at`, `created_at`.
- Purpose: one ranking row per product per research run. Built in v0.7.

`product_watchlists`

- `id`, `organization_id`, `product_id`, `created_at`.
- Unique on (`organization_id`, `product_id`). Built in v0.7.

`inventory_alerts`

- `id`, `organization_id`, `store_id`, `product_id`, `variant_id`, `alert_type`, `severity`, `detail`, `quantity_on_hand`, `days_of_inventory`, `threshold_value`, `status`, `created_at`, `resolved_at`.
- Alert type values: `stockout`, `overstock`, `discrepancy`. Status values: `open`, `acknowledged`, `resolved`. Built in v0.9.

`reorder_recommendations`

- `id`, `organization_id`, `store_id`, `product_id`, `supplier_id`, `recommended_quantity`, `velocity_per_day`, `days_of_inventory`, `lead_time_days`, `safety_days`, `reason`, `status`, `created_at`.
- Status values: `open`, `ordered`, `dismissed`. Built in v0.9.

`competitor_trackings`

- `id`, `organization_id`, `store_id`, `competitor_listing_id`, `title`, `url`, `price_minor`, `currency_code`, `status`, `created_at`, `updated_at`.
- Purpose: configured competitor listings to monitor.

`competitor_price_history`

- `id`, `competitor_tracking_id`, `price_minor`, `currency_code`, `recorded_at`, `created_at`.
- Purpose: price change history.

`csv_imports`

- `id`, `organization_id`, `user_id`, `import_type`, `file_name`, `rows_total`, `rows_succeeded`, `rows_failed`, `status`, `error_summary_json`, `created_at`.
- Import type values: `supplier_catalog`, `supplier_prices`, `supplier_availability`, `products`, `inventory`, `reviews`. The `reviews` value was added by migration 0003; the 0002 constraint did not include it.
- Purpose: CSV import audit trail.

### 3.11 Launch, onboarding, support, monitoring (v1.3, v1.3.1)

- `onboarding_progress`: `id`, `organization_id` (unique), `current_step`, `steps_json`, `completed_at`, `created_at`, `updated_at`. Steps: account, organization, store, plan, first_agent_run. The plan step stores the chosen plan name; other steps store status only.
- `support_requests`: `id`, `organization_id`, `user_id`, `subject`, `category`, `priority`, `status`, `body`, `created_at`, `updated_at`. Category values: billing, account, store_connection, agents, bug, feature, refund, dispute, legal, other. Status values: open, in_progress, waiting_customer, resolved, escalated, closed. Refund, dispute, and legal are escalated at once.
- `support_request_replies`: `id`, `organization_id`, `request_id`, `user_id`, `body`, `is_staff`, `created_at`.
- `beta_readiness_reports`: `id`, `organization_id`, `summary_json`, `generated_by`, `created_at`. The summary is a snapshot: agent run outcomes, decision confidence, approval outcomes, stub token totals, operational failures, open gaps, verdict.
- `alert_rules`: `id`, `organization_id`, `name`, `metric`, `threshold`, `severity`, `channel`, `enabled`, `last_triggered_at`, `created_at`, `updated_at`. Metric values: failed_agent_runs, failed_syncs, pending_approvals, error_log_events, token_usage.
- Migration 0007 also widens the `notifications` check constraint `ck_notification_type` to allow `alert_rule`, using the same batch pattern as migration 0003, so alert rules can notify through the notification engine.
- Purpose: beta and launch tooling. No rows are seeded.

### 3.12 Advanced intelligence and dropshipping (v1.4, v1.4.1)

- `forecasts`: `id`, `organization_id`, `product_id`, `kind`, `method`, `horizon_days`, `inputs_json`, `forecast_value`, `lower_bound`, `upper_bound`, `confidence`, `status`, `reason`, `created_at`. Kind values: demand, inventory, trend. Method values: moving_average, linear_trend, seasonal_naive. Status values: available, unavailable. A forecast is only available when enough stored history exists; the method, inputs, interval, and confidence are stored with it so any forecast can be recomputed by hand.
- `advanced_alerts`: `id`, `organization_id`, `kind`, `severity`, `title`, `detail`, `related_type`, `related_id`, `method`, `inputs_json`, `status`, `created_at`, `updated_at`. Kind values: opportunity, demand_spike, demand_drop, supplier_risk, supplier_failure, return_pattern, competitor_change. Severity values: info, warning, critical. Status values: open, acknowledged, resolved.
- `agent_plans`: `id`, `organization_id`, `name`, `description`, `steps_json`, `output_json`, `status`, `created_at`, `updated_at`. Status values: draft, ready, running, waiting_approval, completed, failed, cancelled. Steps reference Phase 5 workflow names with dependencies; validation is a topological sort.
- `optimization_suggestions`: `id`, `organization_id`, `area`, `suggestion`, `evidence_json`, `status`, `created_at`, `updated_at`. Area values: workflow, agent, rule, approval. Status values: open, applied, dismissed. A suggestion is a recommendation only; generating it never changes a rule, a workflow, or a permission.
- `supplier_switch_requests`: `id`, `organization_id`, `product_id`, `from_supplier_id`, `from_supplier_product_id`, `to_supplier_id`, `to_supplier_product_id`, `reason`, `decision_id`, `approval_id`, `status`, `created_at`, `updated_at`. Status values: pending, approved, rejected, executed, failed. The stored mapping changes only after the approval is granted and the permission check passes at execution time.
- Migration 0008 creates the 5 tables with row level security on all five in PostgreSQL, and indexes `ix_forecasts_org_product` and `ix_advanced_alerts_org_status`.
- Purpose: advanced intelligence and dropshipping monitoring. No rows are seeded.

### 3.13 Enterprise (v1.5)

- `teams`, `team_memberships`, `custom_roles`, `organization_settings`, `ai_cost_budgets`, `data_retention_policies`, `enterprise_usage_overrides`, `integration_settings`, `billing_profiles`, `support_sla_policies`, `data_export_requests`, `production_readiness_reviews`. All 12 are tenant scoped by `organization_id` with row level security in PostgreSQL (migration 0009). No rows are seeded.
- `organization_memberships` gains `custom_role_id` (nullable, foreign key to `custom_roles` on PostgreSQL; added without the constraint on SQLite, where Alembic cannot add a constrained column). `support_requests` gains `assigned_to_user_id` (nullable). `invoices` gains `approved_for_payment` (boolean, default false).
- Purpose: enterprise configuration and records. A custom role adds granular permission keys on top of the built-in role; owner-only keys are stripped from non-owners. Usage overrides apply only on the enterprise plan. Retention policies cover log rows only. A readiness review stores its verdict with the open and closed conditions at review time.
- Migration 0009 also adds 8 composite indexes (see section 4) and enables row level security on the 12 new tables.

## 4. Indexes

Indexes are defined in migrations. Planned indexes include:

- Every `organization_id` column used in a query, usually as part of a composite index with the business key.
- `stores (organization_id, provider, provider_store_id)`.
- `products (organization_id, sku)`, `products (organization_id, gtin)`.
- `listings (store_id, provider_listing_id)`, `listings (organization_id, product_id)`.
- `inventory_levels (store_id, product_id, variant_id)`.
- `orders (store_id, provider_order_id)`, `orders (organization_id, ordered_at)`.
- `order_exceptions (organization_id, status)`.
- `agent_runs (organization_id, agent_id, started_at)`.
- `decisions (organization_id, execution_status)`.
- `approvals (organization_id, status)`.
- `audit_logs (organization_id, created_at)`.
- `usage_records (organization_id, metric, period_start)`.
- `supplier_prices (supplier_id, supplier_product_id, recorded_at)`.
- `forecasts (organization_id, product_id)`.
- `advanced_alerts (organization_id, status)`.
- `product_research_results (organization_id, rank_score)`.
- Migration 0009 (v1.5) adds: `agent_runs (organization_id, status)`, `sync_runs (organization_id, status)`, `products (organization_id, status)`, `orders (organization_id, created_at)`, `integration_logs (organization_id, created_at)`, `notifications (organization_id, created_at)`, `decisions (organization_id, execution_status)`, `usage_records (organization_id, metric)`. All 8 were verified present on live PostgreSQL 16.

No index is added without a query that needs it. Index changes are made through migrations.

## 5. Migrations

- Tool: Alembic, with migration files in `apps/api/alembic/versions/`.
- Every migration has a revision id, a down revision, an up function, and a down function.
- Migrations are run in order, in development, staging, and production, from the same files.
- A migration that changes a table with data must handle existing rows. It must not fail on nulls it did not expect, and it must not delete data silently.
- Migrations are tested against a fresh database and against a database migrated from the previous version.
- No manual schema change is made directly in the database. If a manual change is needed to fix production, it is written as a migration first.

## 6. Data rules

- Tenant isolation: every business query includes `organization_id`. See SECURITY.md section 2 for tenant isolation.
- Money: stored in integer minor units with a currency code, settled in v0.2. One representation only.
- Dates: stored in UTC. The frontend converts to the seller's timezone for display.
- Enums: stored as text with a check constraint, or as a Postgres enum. New values are added through a migration.
- JSON columns: used for structured data that does not need its own table, such as `attributes_json`, `inputs_json`, and `evidence_json`. JSON is not used to hide a missing table.
- Embeddings: stored in a pgvector column on a dedicated table for product and support matching, linked by product id or message id. Embeddings are regenerated when the source text changes. A missing embedding means no match, not a guessed match.
- Deletion: user data deletion requests delete or anonymise personal data and are audit logged. Business records needed for billing and audit are retained for the period required by law and by the data retention policy in SECURITY.md.
- Backups: production backups are daily, with point in time recovery where the host supports it. Backup restoration is tested in v1.5. Backups are not a v0.1 item.

## 7. What is not in v0.1

The first migration is built in v0.2 and v0.3, starting with users, organizations, memberships, stores, plans, and audit logs. It was tested against a fresh SQLite database in the test suite and against a live PostgreSQL 16 database, including upgrade and downgrade. Row level security is enabled on the tenant scoped tables in PostgreSQL as defence in depth; the application level organization filter is the primary control.

Migration 0002, built in v0.4, adds the integration tables: store_credentials, integration_capabilities, sync_runs, integration_logs, webhooks_received, idempotency_keys, products, product_marketplace_mappings, listings, inventory_levels, inventory_movements, orders, order_items, suppliers, supplier_products, supplier_prices, supplier_availability, product_supplier_mappings, and csv_imports. It seeds integration_capabilities with 31 rows: 7 Shopify, 8 eBay, 9 Amazon, 6 supplier_csv, and 1 AliExpress. No live marketplace operation is seeded `supported`. Upgrade and downgrade were run against a live PostgreSQL 16 database in Phase 2: 29 tables and 20 row level security policies after upgrade, 10 tables after downgrade to 0001, 1 after downgrade to base.

Migration 0003, built in v0.7 to v0.9, adds 17 tables: product_variants, product_images, product_history, product_reviews, research_runs, product_research_results, product_rankings, product_watchlists, fee_rules, tax_configs, currency_rates, profit_calculations, profit_scenarios, inventory_alerts, reorder_recommendations, supplier_alerts, and supplier_reliability_scores. It also widens the `ck_csv_import_type` check constraint on csv_imports to include `reviews`; the downgrade restores the 0002 constraint. Upgrade and downgrade were run against a live PostgreSQL 16 database in Phase 3: 46 tables and row level security on the tenant tables after upgrade, 29 tables after downgrade to 0002, 1 after downgrade to base, then back to 46 tables at head.

Migration 0004, built in v1.0 to v1.0.5, adds 19 tables: agents, agent_configs, agent_runs, agent_run_steps, agent_tool_calls, decisions, approvals, execution_history, permissions, emergency_stops, listing_drafts, listing_quality_scores, order_exceptions, customers, conversations, customer_messages, competitor_trackings, competitor_snapshots, and support_templates. It seeds the eight agents. Upgrade and downgrade were run against a live PostgreSQL 16 database in Phase 4: 65 tables and row level security on the tenant tables after upgrade, 46 tables after downgrade to 0003, then back to 65 tables at head.

Migration 0005, built in v1.1 to v1.1.2, adds 7 tables: automation_rules, automation_events, automation_settings, workflow_runs, workflow_steps, purchase_orders, and purchase_order_items. It seeds nothing. Upgrade and downgrade were run against a live PostgreSQL 16 database in Phase 5: 72 tables and row level security on the five tenant tables after upgrade, 0 Phase 5 tables after downgrade to 0004, then back to 72 tables at head.

Migration 0006, built in v1.2 to v1.2.2, adds 8 tables: subscriptions, invoices, payment_attempts, usage_records, notifications, notification_deliveries, notification_preferences, and reports. It seeds nothing: no prices and no Stripe price ids. Upgrade and downgrade were run against a live PostgreSQL 16 database in Phase 6: 80 tables and row level security on the seven tenant tables after upgrade, 72 tables after downgrade to 0005, then back to 80 tables at head.
