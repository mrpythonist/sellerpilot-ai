"""Business rule engine (v1.1).

A rule has a trigger type and a small JSON condition. Conditions use
plain comparisons against the event context:

    {"field": "price_change_pct", "op": ">=", "value": 5}
    {"all": [{...}, {...}]}
    {"any": [{...}, {...}]}
    {"not": {...}}

Field names use dotted paths into the context dict. A missing field
means the condition does not match, never a guessed value. Rules only
start workflows; they never execute a state change.
"""

from sqlalchemy.orm import Session

from ..models import AutomationRule

OPS = (">=", "<=", ">", "<", "==", "!=", "in", "not_in", "contains")


def _lookup(context: dict, field: str):
    current = context
    for part in field.split("."):
        if not isinstance(current, dict) or part not in current:
            return None, False
        current = current[part]
    return current, True


def _compare(op: str, actual, expected) -> bool:
    if op == ">=":
        return actual >= expected
    if op == "<=":
        return actual <= expected
    if op == ">":
        return actual > expected
    if op == "<":
        return actual < expected
    if op == "==":
        return actual == expected
    if op == "!=":
        return actual != expected
    if op == "in":
        return actual in expected
    if op == "not_in":
        return actual not in expected
    if op == "contains":
        return expected in actual
    return False


def evaluate_condition(condition: dict, context: dict) -> bool:
    """Evaluate a rule condition against an event context.

    An empty condition always matches. An unknown shape never matches.
    """
    if not condition:
        return True
    if "all" in condition:
        parts = condition.get("all")
        return isinstance(parts, list) and all(evaluate_condition(part, context) for part in parts)
    if "any" in condition:
        parts = condition.get("any")
        return isinstance(parts, list) and any(evaluate_condition(part, context) for part in parts)
    if "not" in condition:
        return not evaluate_condition(condition["not"], context)
    field = condition.get("field")
    op = condition.get("op")
    if not isinstance(field, str) or op not in OPS or "value" not in condition:
        return False
    actual, found = _lookup(context, field)
    if not found:
        return False
    try:
        return _compare(op, actual, condition["value"])
    except (TypeError, ValueError):
        return False


def match_rules(db: Session, organization_id, trigger_type: str, context: dict) -> list[AutomationRule]:
    """Return the enabled rules for a trigger whose condition matches.

    Highest priority first. Rules are matched in priority order, and a
    rule is matched only when its condition is true for the event.
    """
    rules = (
        db.query(AutomationRule)
        .filter_by(organization_id=organization_id, trigger_type=trigger_type, enabled=True)
        .order_by(AutomationRule.priority.desc(), AutomationRule.created_at.asc())
        .all()
    )
    return [rule for rule in rules if evaluate_condition(rule.condition_json or {}, context)]
