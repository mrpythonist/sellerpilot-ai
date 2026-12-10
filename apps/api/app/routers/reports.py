"""Report endpoints (v1.2.1).

Reports are computed from stored data only. Report scheduling runs
through Celery tasks; Beat wiring is a deployment concern. CSV export
is generated on demand from the same stored rows the report
summarised.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user, get_organization, require_min_role
from ..models import Organization, OrganizationMembership, Report, User
from ..reports import build_report, report_to_csv
from ..schemas import ReportGenerateIn

router = APIRouter(prefix="/api/v1/reports", tags=["reports"])

REPORT_TYPES = ("daily_summary", "weekly_report", "profit", "inventory", "agent_activity", "automation")


def _report_out(report: Report) -> dict:
    return {
        "id": str(report.id),
        "report_type": report.report_type,
        "period_start": report.period_start,
        "period_end": report.period_end,
        "status": report.status,
        "summary": report.summary_json or {},
        "generated_by": report.generated_by,
        "created_at": report.created_at,
    }


@router.get("")
def list_reports(
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    reports = db.query(Report).filter_by(organization_id=org.id).order_by(Report.created_at.desc()).limit(100).all()
    return {"data": [_report_out(report) for report in reports]}


@router.post("/generate", status_code=201)
def generate_report(
    payload: ReportGenerateIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.report_type not in REPORT_TYPES:
        raise HTTPException(status_code=400, detail="Report type is not valid.")
    report = build_report(db, org, payload.report_type, days=payload.days, generated_by="user")
    db.commit()
    return {"data": _report_out(report)}


@router.get("/{report_id}")
def get_report(
    report_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    report = db.query(Report).filter_by(id=report_id, organization_id=org.id).first()
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found.")
    return {"data": _report_out(report)}


@router.get("/{report_id}/export.csv")
def export_report_csv(
    report_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    db: Session = Depends(get_db),
):
    report = db.query(Report).filter_by(id=report_id, organization_id=org.id).first()
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found.")
    csv_text = report_to_csv(db, org, report)
    return PlainTextResponse(
        csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="report-{report.report_type}-{report.id}.csv"'},
    )
