"""Beta-readiness report, computed from stored data only (v1.3).

The report measures what the stored stub runs did. A rate is null
when there is no data behind it, never 0 or 100 by default. It does
not validate the product for real sellers: real validation needs
real sellers, real stores, and real usage, and none of those exist
yet. The gaps list names every open item so the report can never be
read as a launch approval.
"""

from sqlalchemy.orm import Session

from ..database import utcnow
from ..models import (
    AgentRun,
    Approval,
    Decision,
    IntegrationLog,
    Store,
    SyncRun,
)

OPEN_GAPS = [
    "no_live_llm_key",
    "no_real_marketplace_account",
    "no_real_store_synchronised",
    "no_beta_seller",
    "no_live_stripe_key",
    "no_live_mailer",
    "no_production_host",
    "no_production_database",
    "no_domain_or_ssl",
    "no_lawyer_reviewed_terms",
    "no_live_monitoring_provider",
]


def _rate(numerator: int, denominator: int):
    if denominator == 0:
        return None
    return round(numerator / denominator, 4)


def compute_beta_readiness(db: Session, organization_id) -> dict:
    runs = db.query(AgentRun).filter_by(organization_id=organization_id).all()
    run_total = len(runs)
    run_completed = sum(1 for r in runs if r.status == "completed")
    run_failed = sum(1 for r in runs if r.status in ("failed", "timed_out"))
    run_waiting = sum(1 for r in runs if r.status == "waiting_approval")
    tokens_total = sum(r.tokens_used or 0 for r in runs)

    decisions = db.query(Decision).filter_by(organization_id=organization_id).all()
    decision_total = len(decisions)
    confidence_values = [d.confidence for d in decisions if d.confidence is not None]
    avg_confidence = round(sum(confidence_values) / len(confidence_values), 4) if confidence_values else None
    low_confidence = sum(1 for d in decisions if (d.confidence or 0) < 0.5)
    decisions_verified = sum(1 for d in decisions if d.execution_status == "verified")
    decisions_failed = sum(1 for d in decisions if d.execution_status == "failed")

    approvals = db.query(Approval).filter_by(organization_id=organization_id).all()
    approval_total = len(approvals)
    approval_approved = sum(1 for a in approvals if a.status == "approved")
    approval_rejected = sum(1 for a in approvals if a.status == "rejected")
    approval_pending = sum(1 for a in approvals if a.status == "pending")

    failed_syncs = (
        db.query(SyncRun)
        .filter_by(organization_id=organization_id, status="failed")
        .order_by(SyncRun.created_at.desc())
        .limit(10)
        .all()
    )
    error_logs = (
        db.query(IntegrationLog)
        .filter_by(organization_id=organization_id, status="error")
        .order_by(IntegrationLog.created_at.desc())
        .limit(10)
        .all()
    )
    stores = db.query(Store).filter_by(organization_id=organization_id).all()

    failures = []
    for run in runs:
        if run.status in ("failed", "timed_out"):
            failures.append(
                {
                    "type": "agent_run",
                    "id": str(run.id),
                    "agent": run.agent_id,
                    "status": run.status,
                    "error_code": run.error_code,
                    "error_message": run.error_message,
                }
            )
    for sync in failed_syncs:
        failures.append(
            {
                "type": "sync_run",
                "id": str(sync.id),
                "sync_type": sync.sync_type,
                "status": sync.status,
                "error_code": sync.error_code,
                "error_message": sync.error_message,
            }
        )
    for log in error_logs:
        failures.append(
            {
                "type": "integration_log",
                "id": str(log.id),
                "provider": log.provider,
                "operation": log.operation,
                "status": log.status,
                "error_message": getattr(log, "error_message", None),
            }
        )

    return {
        "generated_at": utcnow().isoformat(),
        "source": "stored_data_only",
        "model_source": "stub",
        "agent_runs": {
            "total": run_total,
            "completed": run_completed,
            "failed": run_failed,
            "waiting_approval": run_waiting,
            "success_rate": _rate(run_completed, run_total),
            "failure_rate": _rate(run_failed, run_total),
        },
        "decisions": {
            "total": decision_total,
            "average_confidence": avg_confidence,
            "low_confidence_below_0_5": low_confidence,
            "verified": decisions_verified,
            "failed": decisions_failed,
            "verification_rate": _rate(decisions_verified, decision_total),
        },
        "approvals": {
            "total": approval_total,
            "approved": approval_approved,
            "rejected": approval_rejected,
            "pending": approval_pending,
            "approval_rate": _rate(approval_approved, approval_approved + approval_rejected),
        },
        "ai_costs": {
            "tokens_used_total": tokens_total,
            "provider": "stub",
            "note": (
                "Token counts come from the stub provider only. No live model call has been "
                "made, so no real AI cost exists to report."
            ),
        },
        "stores": {
            "total": len(stores),
            "real_synchronised": 0,
            "note": "No real store has been synchronised. Stores exist only as records or stub connections.",
        },
        "operational_failures": {
            "total": len(failures),
            "failed_agent_runs": run_failed,
            "failed_syncs": len(failed_syncs),
            "error_log_events": len(error_logs),
            "items": failures[:20],
        },
        "open_gaps": list(OPEN_GAPS),
        "verdict": "not_ready_for_beta",
        "verdict_reason": (
            "No real seller, real store, live marketplace account, live LLM key, "
            "production host, or lawyer-reviewed legal document exists yet. "
            "This report measures stub runs only."
        ),
    }
