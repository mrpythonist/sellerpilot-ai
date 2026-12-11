"""Enterprise endpoints (v1.5): teams, custom roles, organization
settings, advanced audit reports, enterprise usage limits,
integration management, advanced billing, support workflows, AI
cost budgets, data retention, data export and deletion, and the
production-readiness review.

Every endpoint is tenant scoped through get_organization and
get_membership, so a caller outside the organization gets 404, the
same as every other router. Nothing here creates a real customer,
a real charge, or a live connection.
"""

import csv
import io
import uuid
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from ..audit import write_audit
from ..database import as_aware, get_db, utcnow
from ..deps import client_ip, get_current_user, get_membership, get_organization, require_min_role
from ..enterprise import (
    check_ai_budget,
    compute_readiness_verdict,
    delete_organization_data,
    effective_limit,
    effective_permissions,
    enforce_ai_budgets,
    export_organization_data,
    get_or_create_budget,
    has_permission,
    run_retention,
    sla_breach_report,
    verify_organization_deleted,
)
from ..models import (
    CUSTOM_PERMISSION_KEYS,
    AuditLog,
    BillingProfile,
    CustomRole,
    DataExportRequest,
    DataRetentionPolicy,
    EnterpriseUsageOverride,
    IntegrationSetting,
    Invoice,
    Organization,
    OrganizationMembership,
    OrganizationSetting,
    ProductionReadinessReview,
    SupportRequest,
    SupportSlaPolicy,
    Team,
    TeamMembership,
    User,
)
from ..schemas import (
    AiCostBudgetIn,
    BillingProfileIn,
    CustomRoleAssignIn,
    CustomRoleCreateIn,
    IntegrationSettingIn,
    OrganizationDeleteIn,
    OrganizationSettingsIn,
    RetentionPolicyIn,
    SlaPolicyIn,
    SupportAssignIn,
    TeamCreateIn,
    TeamMemberIn,
    UsageOverrideIn,
)

router = APIRouter(prefix="/api/v1/organizations/{organization_id}", tags=["enterprise"])

PROVIDERS = ("shopify", "ebay", "amazon", "supplier")
SLA_CATEGORIES = (
    "billing",
    "account",
    "store_connection",
    "agents",
    "bug",
    "feature",
    "refund",
    "dispute",
    "legal",
    "other",
)
USAGE_METRICS = (
    "stores",
    "products_monitored",
    "agent_executions",
    "ai_tokens",
    "workflow_executions",
    "orders_processed",
    "storage_mb",
    "team_members",
)
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def _team_out(team: Team, member_count: int = 0) -> dict:
    return {
        "id": str(team.id),
        "name": team.name,
        "description": team.description,
        "member_count": member_count,
        "created_at": team.created_at.isoformat(),
    }


def _role_out(role: CustomRole) -> dict:
    return {
        "id": str(role.id),
        "name": role.name,
        "description": role.description,
        "permission_keys": list(role.permission_keys_json or []),
        "created_at": role.created_at.isoformat(),
    }


def _settings_out(row: OrganizationSetting) -> dict:
    return {
        "default_currency_code": row.default_currency_code,
        "default_timezone": row.default_timezone,
        "default_language": row.default_language,
        "support_email": row.support_email,
        "notification_email": row.notification_email,
        "weekly_report_day": row.weekly_report_day,
        "updated_at": row.updated_at.isoformat(),
    }


def _get_or_create_settings(db: Session, org_id) -> OrganizationSetting:
    row = db.query(OrganizationSetting).filter_by(organization_id=org_id).first()
    if row is None:
        row = OrganizationSetting(organization_id=org_id)
        db.add(row)
        db.flush()
    return row


def _get_or_create_billing_profile(db: Session, org_id) -> BillingProfile:
    row = db.query(BillingProfile).filter_by(organization_id=org_id).first()
    if row is None:
        row = BillingProfile(organization_id=org_id)
        db.add(row)
        db.flush()
    return row


# --- Teams ---


@router.get("/teams")
def list_teams(
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    rows = db.query(Team).filter_by(organization_id=org.id).order_by(Team.name).all()
    from sqlalchemy import func as _func

    grouped = dict(
        db.query(TeamMembership.team_id, _func.count(TeamMembership.id))
        .filter_by(organization_id=org.id)
        .group_by(TeamMembership.team_id)
        .all()
    )
    return {"data": [_team_out(team, grouped.get(team.id, 0)) for team in rows]}


@router.post("/teams", status_code=201)
def create_team(
    payload: TeamCreateIn,
    request: Request,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    team = Team(
        organization_id=org.id,
        name=payload.name,
        description=payload.description,
        created_by_user_id=user.id,
    )
    db.add(team)
    write_audit(
        db,
        action="team_created",
        resource_type="team",
        resource_id=str(team.id),
        result="success",
        organization_id=org.id,
        user_id=user.id,
        ip_address=client_ip(request),
    )
    db.commit()
    db.refresh(team)
    return {"data": _team_out(team, 0)}


@router.post("/teams/{team_id}/members", status_code=201)
def add_team_member(
    team_id: uuid.UUID,
    payload: TeamMemberIn,
    request: Request,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    team = db.query(Team).filter_by(id=team_id, organization_id=org.id).first()
    if team is None:
        raise HTTPException(status_code=404, detail="Team not found.")
    try:
        target_id = uuid.UUID(payload.user_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="User id is not valid.")
    member = db.query(OrganizationMembership).filter_by(organization_id=org.id, user_id=target_id).first()
    if member is None:
        raise HTTPException(status_code=404, detail="That user is not a member of this organization.")
    existing = db.query(TeamMembership).filter_by(team_id=team.id, user_id=target_id).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail="That user is already on this team.")
    row = TeamMembership(organization_id=org.id, team_id=team.id, user_id=target_id, added_by_user_id=user.id)
    db.add(row)
    db.commit()
    return {"data": {"team_id": str(team.id), "user_id": str(target_id)}}


@router.get("/teams/{team_id}/members")
def list_team_members(
    team_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    team = db.query(Team).filter_by(id=team_id, organization_id=org.id).first()
    if team is None:
        raise HTTPException(status_code=404, detail="Team not found.")
    rows = (
        db.query(TeamMembership, User)
        .join(User, User.id == TeamMembership.user_id)
        .filter(TeamMembership.team_id == team.id)
        .order_by(User.email)
        .all()
    )
    return {
        "data": [{"user_id": str(user.id), "email": user.email, "full_name": user.full_name} for _row, user in rows]
    }


@router.delete("/teams/{team_id}")
def delete_team(
    team_id: uuid.UUID,
    request: Request,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    team = db.query(Team).filter_by(id=team_id, organization_id=org.id).first()
    if team is None:
        raise HTTPException(status_code=404, detail="Team not found.")
    db.query(TeamMembership).filter_by(team_id=team.id).delete()
    db.delete(team)
    write_audit(
        db,
        action="team_deleted",
        resource_type="team",
        resource_id=str(team.id),
        result="success",
        organization_id=org.id,
        user_id=user.id,
        ip_address=client_ip(request),
    )
    db.commit()
    return {"data": {"deleted": True}}


# --- Custom roles and effective permissions ---


@router.get("/custom-roles")
def list_custom_roles(
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    rows = db.query(CustomRole).filter_by(organization_id=org.id).order_by(CustomRole.name).all()
    return {"data": [_role_out(row) for row in rows], "available_keys": list(CUSTOM_PERMISSION_KEYS)}


@router.post("/custom-roles", status_code=201)
def create_custom_role(
    payload: CustomRoleCreateIn,
    request: Request,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    unknown = [key for key in payload.permission_keys if key not in CUSTOM_PERMISSION_KEYS]
    if unknown:
        raise HTTPException(status_code=400, detail=f"Unknown permission keys: {', '.join(unknown)}.")
    existing = db.query(CustomRole).filter_by(organization_id=org.id, name=payload.name).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail="A custom role with that name already exists.")
    role = CustomRole(
        organization_id=org.id,
        name=payload.name,
        description=payload.description,
        permission_keys_json=list(dict.fromkeys(payload.permission_keys)),
        created_by_user_id=user.id,
    )
    db.add(role)
    write_audit(
        db,
        action="custom_role_created",
        resource_type="custom_role",
        resource_id=str(role.id),
        result="success",
        organization_id=org.id,
        user_id=user.id,
        ip_address=client_ip(request),
    )
    db.commit()
    db.refresh(role)
    return {"data": _role_out(role)}


@router.patch("/members/{user_id}/custom-role")
def assign_custom_role(
    user_id: uuid.UUID,
    payload: CustomRoleAssignIn,
    request: Request,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target = db.query(OrganizationMembership).filter_by(organization_id=org.id, user_id=user_id).first()
    if target is None:
        raise HTTPException(status_code=404, detail="Member not found.")
    role_id = None
    if payload.custom_role_id:
        try:
            role_id = uuid.UUID(payload.custom_role_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Custom role id is not valid.")
        role = db.query(CustomRole).filter_by(id=role_id, organization_id=org.id).first()
        if role is None:
            raise HTTPException(status_code=404, detail="Custom role not found.")
    target.custom_role_id = role_id
    write_audit(
        db,
        action="custom_role_assigned",
        resource_type="organization_membership",
        resource_id=str(user_id),
        result="success",
        organization_id=org.id,
        user_id=user.id,
        ip_address=client_ip(request),
        details={"custom_role_id": str(role_id) if role_id else None},
    )
    db.commit()
    return {"data": {"user_id": str(user_id), "custom_role_id": str(role_id) if role_id else None}}


@router.get("/effective-permissions")
def get_effective_permissions(
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(get_membership),
    db: Session = Depends(get_db),
):
    return {
        "data": {
            "role": membership.role,
            "custom_role_id": str(membership.custom_role_id) if membership.custom_role_id else None,
            "permissions": effective_permissions(db, membership),
        }
    }


# --- Organization settings ---


@router.get("/settings")
def get_settings(
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    return {"data": _settings_out(_get_or_create_settings(db, org.id))}


@router.patch("/settings")
def update_settings(
    payload: OrganizationSettingsIn,
    request: Request,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = _get_or_create_settings(db, org.id)
    if payload.default_currency_code is not None:
        row.default_currency_code = payload.default_currency_code.upper()
    if payload.default_timezone is not None:
        row.default_timezone = payload.default_timezone
    if payload.default_language is not None:
        row.default_language = payload.default_language
    if payload.support_email is not None:
        row.support_email = payload.support_email
    if payload.notification_email is not None:
        row.notification_email = payload.notification_email
    if payload.weekly_report_day is not None:
        if payload.weekly_report_day.lower() not in WEEKDAYS:
            raise HTTPException(status_code=400, detail="Weekly report day is not valid.")
        row.weekly_report_day = payload.weekly_report_day.lower()
    write_audit(
        db,
        action="organization_settings_updated",
        resource_type="organization_settings",
        resource_id=str(org.id),
        result="success",
        organization_id=org.id,
        user_id=user.id,
        ip_address=client_ip(request),
    )
    db.commit()
    db.refresh(row)
    return {"data": _settings_out(row)}


# --- Advanced audit reports ---


@router.get("/audit-report")
def audit_report(
    action: str | None = Query(default=None),
    user_id: str | None = Query(default=None),
    result: str | None = Query(default=None),
    days: int = Query(default=30, ge=1, le=3650),
    limit: int = Query(default=100, ge=1, le=500),
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    cutoff = utcnow() - timedelta(days=days)
    query = db.query(AuditLog).filter(AuditLog.organization_id == org.id, AuditLog.created_at >= cutoff)
    if action:
        query = query.filter(AuditLog.action == action)
    if result:
        query = query.filter(AuditLog.result == result)
    if user_id:
        try:
            query = query.filter(AuditLog.user_id == uuid.UUID(user_id))
        except ValueError:
            raise HTTPException(status_code=400, detail="User id is not valid.")
    rows = query.order_by(AuditLog.created_at.desc()).limit(limit).all()
    by_action = {}
    for row in rows:
        by_action[row.action] = by_action.get(row.action, 0) + 1
    return {
        "data": {
            "days": days,
            "total_returned": len(rows),
            "by_action": by_action,
            "entries": [
                {
                    "id": str(row.id),
                    "action": row.action,
                    "resource_type": row.resource_type,
                    "resource_id": row.resource_id,
                    "result": row.result,
                    "user_id": str(row.user_id) if row.user_id else None,
                    "ip_address": row.ip_address,
                    "created_at": row.created_at.isoformat(),
                }
                for row in rows
            ],
        }
    }


@router.get("/audit-report/export.csv", response_class=PlainTextResponse)
def audit_report_csv(
    days: int = Query(default=30, ge=1, le=3650),
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    db: Session = Depends(get_db),
):
    cutoff = utcnow() - timedelta(days=days)
    rows = (
        db.query(AuditLog)
        .filter(AuditLog.organization_id == org.id, AuditLog.created_at >= cutoff)
        .order_by(AuditLog.created_at.desc())
        .limit(5000)
        .all()
    )
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["id", "action", "resource_type", "resource_id", "result", "user_id", "ip_address", "created_at"])
    for row in rows:
        writer.writerow(
            [
                str(row.id),
                row.action,
                row.resource_type,
                row.resource_id or "",
                row.result,
                str(row.user_id) if row.user_id else "",
                row.ip_address or "",
                row.created_at.isoformat(),
            ]
        )
    return PlainTextResponse(content=buffer.getvalue(), media_type="text/csv")


# --- Enterprise usage limits ---


@router.get("/usage-overrides")
def list_usage_overrides(
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    db: Session = Depends(get_db),
):
    rows = db.query(EnterpriseUsageOverride).filter_by(organization_id=org.id).all()
    return {
        "data": [
            {
                "id": str(row.id),
                "metric": row.metric,
                "limit_value": row.limit_value,
                "reason": row.reason,
                "expires_at": row.expires_at.isoformat() if row.expires_at else None,
                "effective": effective_limit(db, org.id, row.metric, None)["source"] == "enterprise_override",
            }
            for row in rows
        ]
    }


@router.post("/usage-overrides", status_code=201)
def create_usage_override(
    payload: UsageOverrideIn,
    request: Request,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.metric not in USAGE_METRICS:
        raise HTTPException(status_code=400, detail="Metric is not valid.")
    expires = None
    if payload.expires_at:
        try:
            expires = as_aware(datetime.fromisoformat(payload.expires_at.replace("Z", "+00:00")))
        except ValueError:
            raise HTTPException(status_code=400, detail="Expiry date is not valid.")
    existing = db.query(EnterpriseUsageOverride).filter_by(organization_id=org.id, metric=payload.metric).first()
    if existing is not None:
        existing.limit_value = payload.limit_value
        existing.reason = payload.reason
        existing.expires_at = expires
        row = existing
    else:
        row = EnterpriseUsageOverride(
            organization_id=org.id,
            metric=payload.metric,
            limit_value=payload.limit_value,
            reason=payload.reason,
            expires_at=expires,
            created_by_user_id=user.id,
        )
        db.add(row)
    write_audit(
        db,
        action="usage_override_set",
        resource_type="enterprise_usage_override",
        resource_id=str(row.id),
        result="success",
        organization_id=org.id,
        user_id=user.id,
        ip_address=client_ip(request),
        details={"metric": payload.metric, "limit_value": payload.limit_value},
    )
    db.commit()
    db.refresh(row)
    return {
        "data": {
            "id": str(row.id),
            "metric": row.metric,
            "limit_value": row.limit_value,
            "reason": row.reason,
            "expires_at": row.expires_at.isoformat() if row.expires_at else None,
            "note": "Overrides apply only on the enterprise plan. On any other plan the plan limit applies.",
        }
    }


# --- Integration management ---


@router.get("/integration-settings")
def list_integration_settings(
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    db: Session = Depends(get_db),
):
    rows = {row.provider: row for row in db.query(IntegrationSetting).filter_by(organization_id=org.id).all()}
    return {
        "data": [
            {
                "provider": provider,
                "enabled": rows[provider].enabled if provider in rows else True,
                "rate_limit_per_minute": rows[provider].rate_limit_per_minute if provider in rows else None,
                "webhooks_enabled": rows[provider].webhooks_enabled if provider in rows else True,
                "auto_sync_enabled": rows[provider].auto_sync_enabled if provider in rows else True,
            }
            for provider in PROVIDERS
        ]
    }


@router.put("/integration-settings/{provider}")
def update_integration_setting(
    provider: str,
    payload: IntegrationSettingIn,
    request: Request,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if provider not in PROVIDERS:
        raise HTTPException(status_code=400, detail="Provider is not valid.")
    row = db.query(IntegrationSetting).filter_by(organization_id=org.id, provider=provider).first()
    if row is None:
        row = IntegrationSetting(organization_id=org.id, provider=provider)
        db.add(row)
    if payload.enabled is not None:
        row.enabled = payload.enabled
    if payload.rate_limit_per_minute is not None:
        row.rate_limit_per_minute = payload.rate_limit_per_minute
    if payload.webhooks_enabled is not None:
        row.webhooks_enabled = payload.webhooks_enabled
    if payload.auto_sync_enabled is not None:
        row.auto_sync_enabled = payload.auto_sync_enabled
    write_audit(
        db,
        action="integration_setting_updated",
        resource_type="integration_setting",
        resource_id=provider,
        result="success",
        organization_id=org.id,
        user_id=user.id,
        ip_address=client_ip(request),
        details={"provider": provider, "enabled": row.enabled},
    )
    db.commit()
    db.refresh(row)
    return {
        "data": {
            "provider": provider,
            "enabled": row.enabled,
            "rate_limit_per_minute": row.rate_limit_per_minute,
            "webhooks_enabled": row.webhooks_enabled,
            "auto_sync_enabled": row.auto_sync_enabled,
        }
    }


# --- Advanced billing ---


@router.get("/billing-profile")
def get_billing_profile(
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    db: Session = Depends(get_db),
):
    row = _get_or_create_billing_profile(db, org.id)
    return {
        "data": {
            "billing_email": row.billing_email,
            "billing_name": row.billing_name,
            "tax_id": row.tax_id,
            "purchase_order_required": row.purchase_order_required,
            "invoice_approval_required": row.invoice_approval_required,
            "dunning_retry_days": row.dunning_retry_days,
        }
    }


@router.patch("/billing-profile")
def update_billing_profile(
    payload: BillingProfileIn,
    request: Request,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = _get_or_create_billing_profile(db, org.id)
    for field in (
        "billing_email",
        "billing_name",
        "tax_id",
        "purchase_order_required",
        "invoice_approval_required",
        "dunning_retry_days",
    ):
        value = getattr(payload, field)
        if value is not None:
            setattr(row, field, value)
    write_audit(
        db,
        action="billing_profile_updated",
        resource_type="billing_profile",
        resource_id=str(org.id),
        result="success",
        organization_id=org.id,
        user_id=user.id,
        ip_address=client_ip(request),
    )
    db.commit()
    db.refresh(row)
    return {
        "data": {
            "billing_email": row.billing_email,
            "billing_name": row.billing_name,
            "tax_id": row.tax_id,
            "purchase_order_required": row.purchase_order_required,
            "invoice_approval_required": row.invoice_approval_required,
            "dunning_retry_days": row.dunning_retry_days,
        }
    }


@router.post("/invoices/{invoice_id}/approve")
def approve_invoice(
    invoice_id: uuid.UUID,
    request: Request,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    invoice = db.query(Invoice).filter_by(id=invoice_id, organization_id=org.id).first()
    if invoice is None:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    if invoice.status == "void":
        raise HTTPException(status_code=400, detail="A void invoice cannot be approved.")
    invoice.approved_for_payment = True
    write_audit(
        db,
        action="invoice_approved",
        resource_type="invoice",
        resource_id=str(invoice.id),
        result="success",
        organization_id=org.id,
        user_id=user.id,
        ip_address=client_ip(request),
        details={"number": invoice.number, "amount_due_minor": invoice.amount_due_minor},
    )
    db.commit()
    return {"data": {"invoice_id": str(invoice.id), "approved_for_payment": True}}


# --- Support workflows: SLA policies, assignment, breaches ---


@router.get("/sla-policies")
def list_sla_policies(
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    db: Session = Depends(get_db),
):
    rows = db.query(SupportSlaPolicy).filter_by(organization_id=org.id).order_by(SupportSlaPolicy.category).all()
    return {
        "data": [
            {
                "category": row.category,
                "first_response_minutes": row.first_response_minutes,
                "resolution_minutes": row.resolution_minutes,
            }
            for row in rows
        ],
        "note": "Targets are recorded and reported. There is no support team yet, so no response time is enforced.",
    }


@router.post("/sla-policies", status_code=201)
def upsert_sla_policy(
    payload: SlaPolicyIn,
    request: Request,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.category not in SLA_CATEGORIES:
        raise HTTPException(status_code=400, detail="Category is not valid.")
    row = db.query(SupportSlaPolicy).filter_by(organization_id=org.id, category=payload.category).first()
    if row is None:
        row = SupportSlaPolicy(organization_id=org.id, category=payload.category)
        db.add(row)
    row.first_response_minutes = payload.first_response_minutes
    row.resolution_minutes = payload.resolution_minutes
    write_audit(
        db,
        action="sla_policy_set",
        resource_type="support_sla_policy",
        resource_id=payload.category,
        result="success",
        organization_id=org.id,
        user_id=user.id,
        ip_address=client_ip(request),
    )
    db.commit()
    db.refresh(row)
    return {
        "data": {
            "category": row.category,
            "first_response_minutes": row.first_response_minutes,
            "resolution_minutes": row.resolution_minutes,
        }
    }


@router.get("/sla-breaches")
def list_sla_breaches(
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    db: Session = Depends(get_db),
):
    return {"data": sla_breach_report(db, org.id)}


@router.post("/support-requests/{request_id}/assign")
def assign_support_request(
    request_id: uuid.UUID,
    payload: SupportAssignIn,
    request: Request,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not has_permission(db, membership, "support.assign"):
        raise HTTPException(status_code=403, detail="This role cannot assign support requests.")
    req = db.query(SupportRequest).filter_by(id=request_id, organization_id=org.id).first()
    if req is None:
        raise HTTPException(status_code=404, detail="Support request not found.")
    try:
        assignee_id = uuid.UUID(payload.user_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="User id is not valid.")
    member = db.query(OrganizationMembership).filter_by(organization_id=org.id, user_id=assignee_id).first()
    if member is None:
        raise HTTPException(status_code=404, detail="That user is not a member of this organization.")
    req.assigned_to_user_id = assignee_id
    if req.status == "open":
        req.status = "in_progress"
    write_audit(
        db,
        action="support_request_assigned",
        resource_type="support_request",
        resource_id=str(req.id),
        result="success",
        organization_id=org.id,
        user_id=user.id,
        ip_address=client_ip(request),
        details={"assigned_to_user_id": str(assignee_id)},
    )
    db.commit()
    return {"data": {"request_id": str(req.id), "assigned_to_user_id": str(assignee_id), "status": req.status}}


# --- AI cost budgets ---


@router.get("/ai-cost-budget")
def get_ai_cost_budget(
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    db: Session = Depends(get_db),
):
    return {"data": check_ai_budget(db, org.id)}


@router.patch("/ai-cost-budget")
def update_ai_cost_budget(
    payload: AiCostBudgetIn,
    request: Request,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    budget = get_or_create_budget(db, org.id)
    for field in (
        "monthly_token_budget",
        "per_run_token_cap",
        "monthly_spend_cap_minor",
        "price_per_million_tokens_minor",
        "preferred_model",
        "fallback_model",
        "enforce_budget",
    ):
        value = getattr(payload, field)
        if value is not None:
            setattr(budget, field, value)
    write_audit(
        db,
        action="ai_cost_budget_updated",
        resource_type="ai_cost_budget",
        resource_id=str(org.id),
        result="success",
        organization_id=org.id,
        user_id=user.id,
        ip_address=client_ip(request),
    )
    db.commit()
    return {"data": check_ai_budget(db, org.id)}


@router.post("/ai-cost-budget/enforce")
def run_budget_enforcement(
    request: Request,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    results = enforce_ai_budgets(db)
    mine = [r for r in results if r["organization_id"] == str(org.id)]
    return {"data": mine[0] if mine else check_ai_budget(db, org.id)}


# --- Data retention ---


@router.get("/retention-policies")
def list_retention_policies(
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    db: Session = Depends(get_db),
):
    rows = db.query(DataRetentionPolicy).filter_by(organization_id=org.id).all()
    return {
        "data": [{"category": row.category, "retain_days": row.retain_days, "enabled": row.enabled} for row in rows]
    }


@router.post("/retention-policies", status_code=201)
def upsert_retention_policy(
    payload: RetentionPolicyIn,
    request: Request,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.category not in ("audit_logs", "integration_logs"):
        raise HTTPException(status_code=400, detail="Category is not valid.")
    row = db.query(DataRetentionPolicy).filter_by(organization_id=org.id, category=payload.category).first()
    if row is None:
        row = DataRetentionPolicy(organization_id=org.id, category=payload.category)
        db.add(row)
    row.retain_days = payload.retain_days
    row.enabled = payload.enabled
    write_audit(
        db,
        action="retention_policy_set",
        resource_type="data_retention_policy",
        resource_id=payload.category,
        result="success",
        organization_id=org.id,
        user_id=user.id,
        ip_address=client_ip(request),
        details={"retain_days": payload.retain_days},
    )
    db.commit()
    db.refresh(row)
    return {"data": {"category": row.category, "retain_days": row.retain_days, "enabled": row.enabled}}


@router.post("/retention/run")
def run_retention_now(
    request: Request,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = run_retention(db, org.id)
    write_audit(
        db,
        action="retention_run",
        resource_type="data_retention_policy",
        resource_id=str(org.id),
        result="success",
        organization_id=org.id,
        user_id=user.id,
        ip_address=client_ip(request),
        details=result["deleted"],
    )
    db.commit()
    return {"data": result}


# --- Data export and deletion ---


@router.post("/data-export", status_code=201)
def create_data_export(
    request: Request,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("owner")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = export_organization_data(db, org.id)
    record = DataExportRequest(organization_id=org.id, user_id=user.id, status="completed", counts_json=data["counts"])
    db.add(record)
    write_audit(
        db,
        action="data_exported",
        resource_type="data_export_request",
        resource_id=str(record.id),
        result="success",
        organization_id=org.id,
        user_id=user.id,
        ip_address=client_ip(request),
        details=data["counts"],
    )
    db.commit()
    return {"data": data}


@router.get("/data-exports")
def list_data_exports(
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(DataExportRequest)
        .filter_by(organization_id=org.id)
        .order_by(DataExportRequest.created_at.desc())
        .limit(20)
        .all()
    )
    return {
        "data": [
            {
                "id": str(row.id),
                "user_id": str(row.user_id),
                "status": row.status,
                "counts": row.counts_json,
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ]
    }


@router.post("/delete")
def delete_organization(
    payload: OrganizationDeleteIn,
    request: Request,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("owner")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Hard delete the organization and all of its data. The caller
    must type DELETE and confirm an export was verified first. This
    cannot be undone. Users are not deleted."""
    if payload.confirm != "DELETE" or not payload.export_verified:
        raise HTTPException(
            status_code=400,
            detail="Deletion needs confirm set to DELETE and export_verified set to true.",
        )
    org_id = org.id
    deleted = delete_organization_data(db, org_id)
    verification = verify_organization_deleted(db, org_id)
    return {"data": {"deleted": deleted, "verification": verification}}


# --- Production-readiness review ---


@router.get("/readiness")
def get_readiness(
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    verdict = compute_readiness_verdict()
    latest = (
        db.query(ProductionReadinessReview)
        .filter_by(organization_id=org.id)
        .order_by(ProductionReadinessReview.created_at.desc())
        .first()
    )
    verdict["latest_stored_review"] = (
        {
            "id": str(latest.id),
            "verdict": latest.verdict,
            "created_at": latest.created_at.isoformat(),
            "notes": latest.notes,
        }
        if latest
        else None
    )
    verdict["monitoring_operational"] = False
    verdict["monitoring_note"] = (
        "No live monitoring provider is connected. Monitoring code exists "
        "(Phase 7), but operational monitoring does not."
    )
    return {"data": verdict}


@router.post("/readiness/review", status_code=201)
def store_readiness_review(
    request: Request,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("admin")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verdict = compute_readiness_verdict()
    review = ProductionReadinessReview(
        organization_id=org.id,
        verdict=verdict["verdict"],
        open_conditions_json=verdict["open_conditions"],
        closed_conditions_json=verdict["closed_conditions"],
        reviewed_by_user_id=user.id,
        notes=verdict["reason"],
    )
    db.add(review)
    write_audit(
        db,
        action="production_readiness_reviewed",
        resource_type="production_readiness_review",
        resource_id=str(review.id),
        result="success",
        organization_id=org.id,
        user_id=user.id,
        ip_address=client_ip(request),
        details={"verdict": verdict["verdict"], "open_count": verdict["open_count"]},
    )
    db.commit()
    db.refresh(review)
    return {
        "data": {
            "id": str(review.id),
            "verdict": review.verdict,
            "verdict_text": verdict["verdict_text"],
            "open_count": verdict["open_count"],
            "created_at": review.created_at.isoformat(),
        }
    }
