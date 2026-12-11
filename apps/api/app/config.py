"""Application settings for SellerPilot AI.

Settings come from environment variables only. No secret is hardcoded.
Money is represented in integer minor units with a currency code throughout
the API and the database. That decision was settled in v0.2, see
docs/decisions/0002-money-minor-units.md.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    app_name: str = "SellerPilot AI"
    api_url: str = "http://localhost:8000"
    app_url: str = "http://localhost:3000"
    secret_key: str = "change-me-to-a-long-random-secret"
    jwt_access_token_expire_minutes: int = 15
    jwt_refresh_token_expire_days: int = 30
    log_level: str = "INFO"

    database_url: str = "postgresql+psycopg://sellerpilot:change-me@localhost:5432/sellerpilot"
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"

    token_encryption_key: str = "change-me-to-a-32-byte-base64-key"

    # LLM provider through LiteLLM (v1.0). Agent reasoning and draft
    # text only, never profit figures. With no key configured the
    # model name stays "stub" and agents use the deterministic stub
    # provider in app/agents/model.py. No live model call is made
    # without a key, and no key is ever logged.
    llm_api_key: str = ""
    llm_model: str = "stub"
    llm_base_url: str = ""
    litellm_api_key: str = ""
    agent_default_timeout_seconds: int = 300
    agent_default_retry_limit: int = 2
    agent_default_token_budget: int = 10000

    # Marketplace integrations (v0.4-v0.6). All values are placeholders
    # until Aqib registers the OAuth apps and supplies real credentials.
    # No real marketplace account is connected in this repository.
    ebay_client_id: str = ""
    ebay_client_secret: str = ""
    ebay_redirect_uri: str = "http://localhost:8000/api/v1/stores/callback/ebay"
    ebay_environment: str = "sandbox"
    ebay_webhook_verification_token: str = ""
    shopify_api_key: str = ""
    shopify_api_secret: str = ""
    shopify_redirect_uri: str = "http://localhost:8000/api/v1/stores/callback/shopify"
    shopify_scopes: str = "read_products,read_inventory,read_orders,read_customers"
    amazon_sp_api_client_id: str = ""
    amazon_sp_api_client_secret: str = ""
    amazon_sp_api_redirect_uri: str = "http://localhost:8000/api/v1/stores/callback/amazon"
    amazon_marketplace_id: str = ""
    amazon_seller_id: str = ""
    amazon_aws_access_key_id: str = ""
    amazon_aws_secret_access_key: str = ""
    amazon_aws_region: str = "us-east-1"
    aliexpress_ds_app_key: str = ""
    aliexpress_ds_app_secret: str = ""

    # Stripe billing (v1.2). Test mode only: a live secret key is
    # refused by the billing client. Plan prices and Stripe price ids
    # are NOT set: no price is configured until Aqib supplies one, so
    # subscriptions record the plan and limits only, with no charge.
    # No real Stripe key exists in this repository.
    stripe_secret_key: str = ""
    stripe_publishable_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_mode: str = "test"

    # Error tracking (v1.3.1). The provider name is configurable, but
    # no provider is connected by default. With the value empty, the
    # error tracking hook in app/launch/monitoring.py records errors
    # in the structured log only and always says so in its return
    # value. No error is ever claimed as sent to a provider.
    error_tracking_provider: str = ""

    # Email. In development with no SMTP host configured, mail is written to
    # a dev outbox file instead of being sent. No real email is ever sent
    # from the dev path, and no token is written to the application logs.
    email_provider: str = "dev"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    email_from: str = "noreply@example.com"
    dev_outbox_path: str = ".dev-outbox.jsonl"
    email_verification_expire_hours: int = 24
    password_reset_expire_hours: int = 2

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


settings = Settings()
