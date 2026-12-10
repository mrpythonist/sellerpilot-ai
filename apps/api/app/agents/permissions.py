"""Permission and Policy Engine checks (v1.0).

Check order, per ARCHITECTURE.md section 12:
1. Is the emergency stop active? If yes, deny.
2. Does the agent have the required permission level for this
   agent, store, and action? The most restrictive setting applies.
3. Is the amount inside the spending limit?
4. Is approval required, and has it been granted for this specific
   action?
Plan limits and usage quotas are not enforced here; billing and
usage metering are v1.2 work, and the check result says so.

A missing permission row means the agent default permission and
the default approval requirement for the action type apply.
"""

from sqlalchemy.orm import Session

from ..models import AgentConfig, EmergencyStop, Permission
from .registry import get_agent

LEVEL_ORDER = {"observe": 1, "recommend": 2, "draft": 3, "approve": 4, "execute": 5}

# Actions that require human approval by default, even when the
# agent has Execute permission.
APPROVAL_REQUIRED_ACTIONS = {"listing_publish", "message_send", "refund", "cancellation", "purchase"}

# Minimum permission level needed to attempt each action type.
ACTION_MIN_LEVEL = {
    "listing_publish": "execute",
    "message_send": "execute",
    "refund": "execute",
    "cancellation": "execute",
    "purchase": "execute",
    "price_change": "execute",
    "supplier_switch": "execute",
    "listing_draft": "draft",
    "message_draft": "draft",
    "recommend": "recommend",
    "observe": "observe",
    "other": "execute",
}


def emergency_stop_active(db: Session, organization_id) -> bool:
    row = (
        db.query(EmergencyStop)
        .filter_by(organization_id=organization_id, active=True)
        .order_by(EmergencyStop.activated_at.desc())
        .first()
    )
    return row is not None


def effective_permission_level(db: Session, organization_id, agent_name: str, store_id, action_type: str) -> str:
    """Most restrictive permission level for an agent, store, and action."""
    entry = get_agent(agent_name)
    level = entry["default_permission"] if entry else "observe"
    config = db.query(AgentConfig).filter_by(organization_id=organization_id, agent_id=agent_name).first()
    if config is not None:
        level = config.permission_level
    rows = (
        db.query(Permission)
        .filter_by(organization_id=organization_id, agent_id=agent_name, action_type=action_type)
        .all()
    )
    for row in rows:
        if row.store_id is None or (store_id is not None and str(row.store_id) == str(store_id)):
            if LEVEL_ORDER.get(row.permission_level, 0) < LEVEL_ORDER.get(level, 0):
                level = row.permission_level
    return level


def check_permission(
    db: Session,
    *,
    organization_id,
    agent_name: str,
    store_id=None,
    action_type: str,
    amount_minor: int | None = None,
    approval_granted: bool = False,
) -> dict:
    """Check whether an agent may perform an action.

    Returns allowed, reason, requires_approval, and the effective
    permission level. A denial is always logged by the caller.
    """
    if emergency_stop_active(db, organization_id):
        return {
            "allowed": False,
            "reason": "Emergency stop is active for this organization.",
            "requires_approval": True,
            "permission_level": "observe",
            "emergency_stop_active": True,
        }
    level = effective_permission_level(db, organization_id, agent_name, store_id, action_type)
    required = ACTION_MIN_LEVEL.get(action_type, "execute")
    if LEVEL_ORDER.get(level, 0) < LEVEL_ORDER.get(required, 99):
        return {
            "allowed": False,
            "reason": f"Agent permission level {level} is below the required level {required} for {action_type}.",
            "requires_approval": True,
            "permission_level": level,
            "emergency_stop_active": False,
        }
    row = (
        db.query(Permission)
        .filter_by(organization_id=organization_id, agent_id=agent_name, action_type=action_type)
        .first()
    )
    requires_approval = True
    if row is not None:
        requires_approval = row.requires_approval
        if (
            row.spending_limit_minor is not None
            and amount_minor is not None
            and amount_minor > row.spending_limit_minor
        ):
            return {
                "allowed": False,
                "reason": f"Amount {amount_minor} exceeds the spending limit {row.spending_limit_minor}.",
                "requires_approval": True,
                "permission_level": level,
                "emergency_stop_active": False,
            }
    elif action_type in APPROVAL_REQUIRED_ACTIONS:
        requires_approval = True
    else:
        requires_approval = False
    if requires_approval and not approval_granted:
        return {
            "allowed": False,
            "reason": f"Action {action_type} requires human approval, which has not been granted.",
            "requires_approval": True,
            "permission_level": level,
            "emergency_stop_active": False,
        }
    return {
        "allowed": True,
        "reason": "Permission check passed.",
        "requires_approval": requires_approval,
        "permission_level": level,
        "emergency_stop_active": False,
        "plan_limits_checked": False,
    }
