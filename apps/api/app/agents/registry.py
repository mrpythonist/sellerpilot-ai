"""Agent registry (v1.0).

The registry is the source of truth for which agents exist. An
agent that is not registered here cannot run: the execution engine
rejects unknown agent names before any work starts. The three
deterministic intelligence agents are registered with kind
"deterministic" and run the Phase 3 intelligence modules directly;
the five workflow agents have kind "langgraph" and run a LangGraph
state graph. Default permissions are restrictive, matching
ARCHITECTURE.md section 4.
"""

AGENT_REGISTRY: dict[str, dict] = {
    "product_research": {
        "name": "product_research",
        "version": "1.0.0",
        "kind": "langgraph",
        "description": "Discovers trending, profitable, commercially viable products from stored evidence.",
        "default_permission": "recommend",
        "allowed_tools": [
            "research_compute",
            "research_trends",
            "supplier_matches",
            "profit_calculate",
            "inventory_evaluate",
        ],
        "config_schema": {
            "enabled": True,
            "permission_level": "recommend",
            "schedule": None,
            "model": "stub",
            "token_budget": 10000,
            "timeout_seconds": 300,
            "retry_limit": 2,
            "settings": {"category": None, "product_ids": []},
        },
    },
    "competitor_intelligence": {
        "name": "competitor_intelligence",
        "version": "1.0.0",
        "kind": "langgraph",
        "description": "Monitors configured competitor listings from permitted data and reports changes.",
        "default_permission": "recommend",
        "allowed_tools": ["competitor_compare", "competitor_snapshots"],
        "config_schema": {
            "enabled": True,
            "permission_level": "recommend",
            "schedule": None,
            "model": "stub",
            "token_budget": 10000,
            "timeout_seconds": 300,
            "retry_limit": 2,
            "settings": {"tracked_product_ids": []},
        },
    },
    "listing_optimization": {
        "name": "listing_optimization",
        "version": "1.0.0",
        "kind": "langgraph",
        "description": "Analyses listings and prepares improved drafts for seller approval.",
        "default_permission": "draft",
        "allowed_tools": ["listing_quality", "listing_draft_text", "profit_calculate"],
        "config_schema": {
            "enabled": True,
            "permission_level": "draft",
            "schedule": None,
            "model": "stub",
            "token_budget": 10000,
            "timeout_seconds": 300,
            "retry_limit": 2,
            "settings": {"listing_ids": []},
        },
    },
    "inventory_intelligence": {
        "name": "inventory_intelligence",
        "version": "1.0.0",
        "kind": "deterministic",
        "description": "Deterministic inventory analysis from Phase 3: velocity, days of inventory, alerts, reorder.",
        "default_permission": "recommend",
        "allowed_tools": ["inventory_evaluate"],
        "config_schema": {
            "enabled": True,
            "permission_level": "recommend",
            "schedule": None,
            "model": "stub",
            "token_budget": 0,
            "timeout_seconds": 300,
            "retry_limit": 2,
            "settings": {},
        },
    },
    "profit_intelligence": {
        "name": "profit_intelligence",
        "version": "1.0.0",
        "kind": "deterministic",
        "description": "Deterministic profit calculation from Phase 3. No language model produces profit figures.",
        "default_permission": "observe",
        "allowed_tools": ["profit_calculate"],
        "config_schema": {
            "enabled": True,
            "permission_level": "observe",
            "schedule": None,
            "model": "stub",
            "token_budget": 0,
            "timeout_seconds": 300,
            "retry_limit": 2,
            "settings": {},
        },
    },
    "supplier_intelligence": {
        "name": "supplier_intelligence",
        "version": "1.0.0",
        "kind": "deterministic",
        "description": "Deterministic supplier analysis from Phase 3: reliability, price and availability history.",
        "default_permission": "recommend",
        "allowed_tools": ["supplier_reliability", "supplier_matches"],
        "config_schema": {
            "enabled": True,
            "permission_level": "recommend",
            "schedule": None,
            "model": "stub",
            "token_budget": 0,
            "timeout_seconds": 300,
            "retry_limit": 2,
            "settings": {},
        },
    },
    "customer_support": {
        "name": "customer_support",
        "version": "1.0.0",
        "kind": "langgraph",
        "description": "Triages customer messages, retrieves order context, and drafts replies for approval.",
        "default_permission": "draft",
        "allowed_tools": ["support_classify", "support_order_context", "support_draft_reply"],
        "config_schema": {
            "enabled": True,
            "permission_level": "draft",
            "schedule": None,
            "model": "stub",
            "token_budget": 10000,
            "timeout_seconds": 300,
            "retry_limit": 2,
            "settings": {"conversation_ids": []},
        },
    },
    "order_operations": {
        "name": "order_operations",
        "version": "1.0.0",
        "kind": "langgraph",
        "description": "Detects order exceptions and coordinates approved resolutions.",
        "default_permission": "recommend",
        "allowed_tools": ["order_exceptions_detect", "inventory_evaluate", "supplier_reliability"],
        "config_schema": {
            "enabled": True,
            "permission_level": "recommend",
            "schedule": None,
            "model": "stub",
            "token_budget": 10000,
            "timeout_seconds": 300,
            "retry_limit": 2,
            "settings": {"store_ids": []},
        },
    },
}


def get_agent(name: str) -> dict | None:
    """Return the registry entry for an agent name, or None."""
    return AGENT_REGISTRY.get(name)


def agent_names() -> list[str]:
    return list(AGENT_REGISTRY)
