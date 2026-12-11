"""Multi-agent planning (v1.4).

A plan sequences the Phase 5 workflows with dependencies: each step
names one workflow, lists the steps it depends on, and carries its
inputs. Steps run in dependency order through run_workflow, sharing
one correlation id, and a step never starts before its dependencies
have completed. A plan that waits for a human approval inside a
workflow stops with status waiting_approval, like the workflow
itself, and resumes through the normal approval flow.

Planning adds a layer on top of the existing workflows; it is not a
new orchestration engine. A cycle in the dependencies, an unknown
workflow, or a step that depends on a step that does not exist is
rejected when the plan is created, never at run time.
"""

import uuid

from sqlalchemy.orm import Session

from ..automation import WORKFLOWS, run_workflow
from ..models import AgentPlan, Organization, User


def validate_steps(steps: list) -> tuple[bool, str | None, list[dict]]:
    """Validate plan steps and return them in dependency order.

    Each step is a dict with name, workflow, depends_on (a list of
    step names, optional), and inputs (optional). Returns valid,
    error, and the steps sorted so dependencies come first.
    """
    if not steps:
        return False, "A plan needs at least one step.", []
    names = []
    for step in steps:
        if not isinstance(step, dict):
            return False, "Every step must be an object with a name and a workflow.", []
        if not step.get("name") or not isinstance(step["name"], str):
            return False, "Every step needs a name.", []
        if step["name"] in names:
            return False, f"Step name '{step['name']}' is used twice.", []
        names.append(step["name"])
        if step.get("workflow") not in WORKFLOWS:
            return False, f"Unknown workflow: {step.get('workflow')}.", []
        depends_on = step.get("depends_on") or []
        if not isinstance(depends_on, list):
            return False, f"Step '{step['name']}' has depends_on that is not a list.", []
        for dependency in depends_on:
            if dependency == step["name"]:
                return False, f"Step '{step['name']}' depends on itself.", []
            if dependency not in names and dependency not in [s.get("name") for s in steps]:
                return False, f"Step '{step['name']}' depends on unknown step '{dependency}'.", []
    # Topological sort: a step is ready when all its dependencies
    # have been emitted. A pass that emits nothing means a cycle.
    ordered: list[dict] = []
    emitted: set[str] = set()
    remaining = list(steps)
    while remaining:
        progress = False
        for step in list(remaining):
            depends_on = step.get("depends_on") or []
            if all(dependency in emitted for dependency in depends_on):
                ordered.append(step)
                emitted.add(step["name"])
                remaining.remove(step)
                progress = True
        if not progress:
            return False, "The step dependencies contain a cycle.", []
    return True, None, ordered


def create_plan(
    db: Session, org: Organization, *, name: str, steps: list, description: str | None = None, user: User | None = None
) -> tuple[AgentPlan | None, str | None]:
    """Create a plan after validating its steps. Returns plan, error."""
    valid, error, ordered = validate_steps(steps)
    if not valid:
        return None, error
    plan = AgentPlan(
        organization_id=org.id,
        name=name,
        description=description,
        steps_json=ordered,
        status="ready",
        created_by=user.email if user else "system",
    )
    db.add(plan)
    db.flush()
    return plan, None


def execute_plan(db: Session, org: Organization, plan: AgentPlan, *, user: User | None = None) -> dict:
    """Run a plan's steps in dependency order through run_workflow.

    Each step runs the named workflow with the step inputs plus the
    outputs of the steps it depends on. A step that ends waiting for
    approval stops the plan with status waiting_approval; a failed
    step stops it with status failed. The caller commits.
    """
    if plan.status not in ("ready", "draft"):
        return {"executed": False, "reason": f"Plan status is '{plan.status}'; only a ready plan can run."}
    valid, error, ordered = validate_steps(plan.steps_json or [])
    if not valid:
        plan.status = "failed"
        db.flush()
        return {"executed": False, "reason": error}
    correlation_id = uuid.uuid4().hex
    plan.status = "running"
    db.flush()
    outputs: dict[str, dict] = {}
    step_results: list[dict] = []
    for step in ordered:
        inputs = dict(step.get("inputs") or {})
        for dependency in step.get("depends_on") or []:
            inputs.update(outputs.get(dependency) or {})
        try:
            run = run_workflow(
                db,
                org,
                step["workflow"],
                trigger="plan",
                inputs=inputs,
                user=user,
                correlation_id=correlation_id,
            )
        except Exception as exc:  # noqa: BLE001 - recorded on the plan, not swallowed
            plan.status = "failed"
            plan.output_json = {"steps": step_results, "error": str(exc)}
            db.flush()
            return {"executed": False, "reason": str(exc), "steps": step_results}
        step_output = {
            "name": step["name"],
            "workflow": step["workflow"],
            "status": run.status,
            "workflow_run_id": str(run.id),
        }
        step_results.append(step_output)
        outputs[step["name"]] = {"workflow_run_id": str(run.id), "status": run.status}
        if run.status == "waiting_approval":
            plan.status = "waiting_approval"
            plan.output_json = {"steps": step_results}
            db.flush()
            return {"executed": True, "status": "waiting_approval", "steps": step_results}
        if run.status == "failed":
            plan.status = "failed"
            plan.output_json = {"steps": step_results}
            db.flush()
            return {"executed": True, "status": "failed", "steps": step_results}
    plan.status = "completed"
    plan.output_json = {"steps": step_results}
    db.flush()
    return {"executed": True, "status": "completed", "steps": step_results}
