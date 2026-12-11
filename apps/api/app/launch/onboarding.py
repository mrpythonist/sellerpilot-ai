"""Guided onboarding workflow (v1.3.1).

Five steps: account, organization, store, plan, first_agent_run.
A step completes only when the stored record behind it exists.
The account step completes when the user who owns the organization
has a verified email. The store step completes when a store record
exists; a real marketplace connection is still unavailable, so the
stored step records whether the store is a stub or test connection
and the API says so. The plan step completes when the organization
has a subscription row or an explicit plan choice recorded. The
first agent run step completes when at least one agent run exists
for the organization, stub runs included.
"""

from sqlalchemy.orm import Session

from ..database import utcnow
from ..models import (
    AgentRun,
    OnboardingProgress,
    Organization,
    Store,
    Subscription,
    User,
)


def step_states(db: Session, org: Organization, user: User, progress: OnboardingProgress | None) -> dict:
    stored = (progress.steps_json or {}) if progress else {}
    account_done = user.email_verified_at is not None
    organization_done = org is not None
    store = db.query(Store).filter_by(organization_id=org.id).first()
    store_done = store is not None
    subscription = db.query(Subscription).filter_by(organization_id=org.id).first()
    plan_choice = stored.get("plan", {}).get("plan_name")
    plan_done = subscription is not None or bool(plan_choice)
    plan_name = None
    if subscription is not None:
        from ..models import Plan

        plan_row = db.get(Plan, subscription.plan_id)
        plan_name = plan_row.name if plan_row else None
    elif plan_choice:
        plan_name = plan_choice
    run = db.query(AgentRun).filter_by(organization_id=org.id).first()
    run_done = run is not None
    states = {
        "account": {
            "status": "done" if account_done else "pending",
            "detail": "Email verified." if account_done else "Verify your email address.",
        },
        "organization": {
            "status": "done" if organization_done else "pending",
            "detail": f"Organization {org.name} created." if organization_done else "Create an organization.",
        },
        "store": {
            "status": "done" if store_done else "pending",
            "detail": (
                f"Store {store.name} added ({store.provider}). Real marketplace connection is "
                "unavailable; this is a stub or test connection."
                if store_done
                else "Add a store. Real marketplace connection is unavailable; "
                "a stub or test store is the only option today."
            ),
        },
        "plan": {
            "status": "done" if plan_done else "pending",
            "detail": (
                f"Plan {plan_name} selected. Prices are not set yet."
                if plan_done
                else "Choose a plan. Prices are not set yet."
            ),
        },
        "first_agent_run": {
            "status": "done" if run_done else "pending",
            "detail": "An agent run exists (stub provider)."
            if run_done
            else "Run an agent. Runs use the stub provider until an LLM key is configured.",
        },
    }
    return states


def _rebuild_steps_json(progress: OnboardingProgress | None, states: dict) -> dict:
    """Rebuild the stored step map from computed states.

    Per-step extras are kept: the plan step stores the chosen plan
    name, which is what makes the plan step complete. Rebuilding
    with status only would wipe the choice and the step would flip
    back to pending on the next read.
    """
    stored = (progress.steps_json or {}) if progress else {}
    rebuilt = {}
    for name, state in states.items():
        entry = dict(stored.get(name, {}))
        entry["status"] = state["status"]
        rebuilt[name] = entry
    return rebuilt


def get_or_create_progress(db: Session, org: Organization, user: User) -> OnboardingProgress:
    progress = db.query(OnboardingProgress).filter_by(organization_id=org.id).first()
    states = step_states(db, org, user, progress)
    if progress is None:
        progress = OnboardingProgress(
            organization_id=org.id,
            current_step="account",
            steps_json={name: {"status": s["status"]} for name, s in states.items()},
        )
        db.add(progress)
        db.flush()
    else:
        progress.steps_json = _rebuild_steps_json(progress, states)
    ordered = ["account", "organization", "store", "plan", "first_agent_run"]
    done = [name for name in ordered if states[name]["status"] == "done"]
    progress.current_step = next((name for name in ordered if name not in done), "first_agent_run")
    if len(done) == len(ordered):
        progress.current_step = "first_agent_run"
        if progress.completed_at is None:
            progress.completed_at = utcnow()
    db.flush()
    return progress


def advance_step(
    db: Session, org: Organization, user: User, step: str, extra: dict | None = None
) -> OnboardingProgress:
    """Recompute progress from stored records and record a plan choice.

    The step argument names the step the seller is working on, but
    completion is decided by stored records, not by the request. The
    only client supplied fact stored is the plan choice, and it only
    completes the plan step when it names a real plan.
    """
    from ..models import Plan

    progress = get_or_create_progress(db, org, user)
    states = step_states(db, org, user, progress)
    if step == "plan" and extra and extra.get("plan_name"):
        plan = db.query(Plan).filter_by(name=extra["plan_name"]).first()
        if plan is None:
            raise ValueError(f"Unknown plan: {extra['plan_name']}")
        stored = dict(progress.steps_json or {})
        stored["plan"] = {"status": "done", "plan_name": plan.name}
        progress.steps_json = stored
        states = step_states(db, org, user, progress)
    progress.steps_json = _rebuild_steps_json(progress, states)
    ordered = ["account", "organization", "store", "plan", "first_agent_run"]
    done = [name for name in ordered if states[name]["status"] == "done"]
    progress.current_step = next((name for name in ordered if name not in done), "first_agent_run")
    if len(done) == len(ordered) and progress.completed_at is None:
        progress.completed_at = utcnow()
    db.flush()
    return progress
