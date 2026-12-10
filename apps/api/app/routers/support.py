"""Customer support conversations, templates, and analytics (v1.0.4).

Drafts are built from templates or the deterministic stub
provider, using stored order context only. Sending is a
controlled action: a human sends from here, or approves an agent
draft in the Approval Centre. No adapter supports sending yet,
so a send attempt is recorded as not supported and no outbound
message row is created. Sensitive cases are escalated, never
auto-sent.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..agents.permissions import check_permission
from ..agents.support import classify_message, is_sensitive, render_template
from ..database import get_db, utcnow
from ..deps import get_current_user, get_organization, require_min_role
from ..integrations.base import NotSupportedError
from ..integrations.sync import get_adapter, read_access_token
from ..models import (
    Conversation,
    Customer,
    CustomerMessage,
    Order,
    Organization,
    OrganizationMembership,
    Store,
    SupportTemplate,
    User,
)
from ..schemas import SupportDraftIn, SupportSendIn, SupportTemplateCreateIn

router = APIRouter(prefix="/api/v1", tags=["support"])


def _conversation_out(conversation: Conversation, db: Session) -> dict:
    customer = db.get(Customer, conversation.customer_id) if conversation.customer_id else None
    latest = (
        db.query(CustomerMessage)
        .filter_by(conversation_id=conversation.id)
        .order_by(CustomerMessage.created_at.desc())
        .first()
    )
    return {
        "id": str(conversation.id),
        "store_id": str(conversation.store_id) if conversation.store_id else None,
        "customer_id": str(conversation.customer_id) if conversation.customer_id else None,
        "customer_name": customer.name if customer else None,
        "customer_email": customer.email if customer else None,
        "order_id": str(conversation.order_id) if conversation.order_id else None,
        "provider_conversation_id": conversation.provider_conversation_id,
        "status": conversation.status,
        "last_message_at": conversation.last_message_at.isoformat() if conversation.last_message_at else None,
        "latest_message": (
            {"body": latest.body, "direction": latest.direction, "classification": latest.classification}
            if latest
            else None
        ),
        "created_at": conversation.created_at.isoformat(),
    }


def _get_conversation_scoped(conversation_id: uuid.UUID, org: Organization, db: Session) -> Conversation:
    conversation = db.query(Conversation).filter_by(id=conversation_id, organization_id=org.id).first()
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return conversation


@router.get("/support/conversations")
def list_conversations(
    organization_id: uuid.UUID,
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    query = db.query(Conversation).filter_by(organization_id=org.id)
    if status:
        query = query.filter_by(status=status)
    rows = query.order_by(Conversation.last_message_at.desc()).limit(limit).all()
    return {"data": [_conversation_out(row, db) for row in rows]}


@router.get("/support/conversations/{conversation_id}")
def get_conversation(
    conversation_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    conversation = _get_conversation_scoped(conversation_id, org, db)
    messages = (
        db.query(CustomerMessage).filter_by(conversation_id=conversation.id).order_by(CustomerMessage.created_at).all()
    )
    data = _conversation_out(conversation, db)
    data["messages"] = [
        {
            "id": str(message.id),
            "direction": message.direction,
            "sender": message.sender,
            "body": message.body,
            "classification": message.classification,
            "sent_at": message.sent_at.isoformat() if message.sent_at else None,
            "created_at": message.created_at.isoformat(),
        }
        for message in messages
    ]
    return {"data": data}


@router.post("/support/conversations/{conversation_id}/draft")
def draft_reply(
    conversation_id: uuid.UUID,
    payload: SupportDraftIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("operator")),
    db: Session = Depends(get_db),
):
    conversation = _get_conversation_scoped(conversation_id, org, db)
    latest = (
        db.query(CustomerMessage)
        .filter_by(conversation_id=conversation.id, direction="inbound")
        .order_by(CustomerMessage.created_at.desc())
        .first()
    )
    if latest is None:
        raise HTTPException(status_code=404, detail="No inbound message found for this conversation.")
    classification = classify_message(latest.body)
    latest.classification = classification["classification"]
    order = db.get(Order, conversation.order_id) if conversation.order_id else None
    template = None
    if payload.template_id:
        template = db.query(SupportTemplate).filter_by(id=payload.template_id, organization_id=org.id).first()
        if template is None:
            raise HTTPException(status_code=404, detail="Support template not found.")
    if template is None:
        template = (
            db.query(SupportTemplate)
            .filter_by(organization_id=org.id, category=classification["classification"])
            .first()
        )
    if template is not None:
        reply = render_template(
            template.body_template,
            {"order_number": order.order_number if order else ""},
        )
    else:
        from ..agents.model import StubProvider

        text, _tokens = StubProvider().complete(
            task="support_reply",
            payload={
                "classification": classification["classification"],
                "order_number": order.order_number if order else "",
            },
        )
        import json

        reply = json.loads(text)["reply"]
    sensitive = is_sensitive(classification["classification"]) or classification.get("sensitive", False)
    db.commit()
    return {
        "data": {
            "conversation_id": str(conversation.id),
            "message_id": str(latest.id),
            "classification": classification["classification"],
            "sensitive": sensitive,
            "reply": reply,
            "template_id": str(template.id) if template else None,
        }
    }


@router.post("/support/conversations/{conversation_id}/send")
def send_reply(
    conversation_id: uuid.UUID,
    payload: SupportSendIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("operator")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conversation = _get_conversation_scoped(conversation_id, org, db)
    if conversation.status == "escalated":
        raise HTTPException(
            status_code=409, detail="Conversation is escalated and needs a human reply outside the agent flow."
        )
    store = db.get(Store, conversation.store_id) if conversation.store_id else None
    if store is None:
        raise HTTPException(status_code=404, detail="Store not found.")
    check = check_permission(
        db,
        organization_id=org.id,
        agent_name="customer_support",
        store_id=store.id,
        action_type="message_send",
        approval_granted=True,
    )
    if not check["allowed"]:
        raise HTTPException(status_code=403, detail=check["reason"])
    try:
        adapter = get_adapter(store.provider)
        access_token = read_access_token(db, store.id)
        adapter.send_message(
            access_token=access_token or "",
            message_payload={"body": payload.body, "conversation_id": str(conversation.id)},
            shop=store.provider_store_id,
        )
    except NotSupportedError as exc:
        return {
            "data": {
                "conversation_id": str(conversation.id),
                "result": "not_supported",
                "reason": f"Message sending is not supported by the {store.provider} adapter yet: {exc}.",
                "message": None,
            }
        }
    message = CustomerMessage(
        conversation_id=conversation.id,
        direction="outbound",
        sender=user.email or "seller",
        body=payload.body,
        classification="draft",
        sent_at=utcnow(),
    )
    db.add(message)
    conversation.status = "waiting_customer"
    db.commit()
    db.refresh(message)
    return {
        "data": {
            "conversation_id": str(conversation.id),
            "result": "sent",
            "message": {
                "id": str(message.id),
                "direction": message.direction,
                "sender": message.sender,
                "body": message.body,
                "sent_at": message.sent_at.isoformat(),
            },
        }
    }


@router.post("/support/conversations/{conversation_id}/escalate")
def escalate_conversation(
    conversation_id: uuid.UUID,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("operator")),
    db: Session = Depends(get_db),
):
    conversation = _get_conversation_scoped(conversation_id, org, db)
    if conversation.status == "escalated":
        raise HTTPException(status_code=409, detail="Conversation is already escalated.")
    conversation.status = "escalated"
    db.commit()
    return {"data": _conversation_out(conversation, db)}


@router.get("/support/templates")
def list_templates(
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    rows = db.query(SupportTemplate).filter_by(organization_id=org.id).order_by(SupportTemplate.name).all()
    return {
        "data": [
            {"id": str(row.id), "name": row.name, "category": row.category, "body_template": row.body_template}
            for row in rows
        ]
    }


@router.post("/support/templates", status_code=201)
def create_template(
    payload: SupportTemplateCreateIn,
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("manager")),
    db: Session = Depends(get_db),
):
    template = SupportTemplate(
        organization_id=org.id,
        name=payload.name,
        category=payload.category,
        body_template=payload.body_template,
    )
    db.add(template)
    db.commit()
    db.refresh(template)
    return {
        "data": {
            "id": str(template.id),
            "name": template.name,
            "category": template.category,
            "body_template": template.body_template,
        }
    }


@router.get("/support/analytics")
def support_analytics(
    organization_id: uuid.UUID,
    org: Organization = Depends(get_organization),
    membership: OrganizationMembership = Depends(require_min_role("viewer")),
    db: Session = Depends(get_db),
):
    """Counts from stored messages only. No volume is invented."""
    conversations = db.query(Conversation).filter_by(organization_id=org.id).all()
    conversation_ids = [row.id for row in conversations]
    messages = (
        db.query(CustomerMessage).filter(CustomerMessage.conversation_id.in_(conversation_ids)).all()
        if conversation_ids
        else []
    )
    by_classification: dict[str, int] = {}
    by_direction: dict[str, int] = {}
    for message in messages:
        by_classification[message.classification] = by_classification.get(message.classification, 0) + 1
        by_direction[message.direction] = by_direction.get(message.direction, 0) + 1
    by_status: dict[str, int] = {}
    for conversation in conversations:
        by_status[conversation.status] = by_status.get(conversation.status, 0) + 1
    return {
        "data": {
            "conversations": len(conversations),
            "messages": len(messages),
            "by_status": by_status,
            "by_classification": by_classification,
            "by_direction": by_direction,
        }
    }
