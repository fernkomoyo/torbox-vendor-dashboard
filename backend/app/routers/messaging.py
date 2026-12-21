from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_admin
from app.models import AuditAction
from app.schemas import AdminUser, MessageSettingsOut, MessageSettingsUpdate
from app.services.messaging import (
    DEFAULT_RENEWAL_TEMPLATE,
    DEFAULT_WELCOME_TEMPLATE,
    get_or_create_message_settings,
)
from app.services.sync_service import record_audit_log

router = APIRouter(prefix="/api/messaging", tags=["messaging"])


@router.get("/settings", response_model=MessageSettingsOut)
async def get_message_settings(
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
) -> MessageSettingsOut:
    _ = admin
    row = await get_or_create_message_settings(db)
    await db.commit()
    await db.refresh(row)
    return MessageSettingsOut.model_validate(row)


@router.patch("/settings", response_model=MessageSettingsOut)
async def update_message_settings(
    payload: MessageSettingsUpdate,
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
) -> MessageSettingsOut:
    row = await get_or_create_message_settings(db)
    changes: list[str] = []

    if payload.service_name is not None:
        row.service_name = payload.service_name.strip()
        changes.append("service_name")

    for field in (
        "zelle_handle",
        "venmo_handle",
        "cashapp_handle",
        "paypal_handle",
        "apple_pay_handle",
    ):
        if field in payload.model_fields_set:
            raw = getattr(payload, field)
            setattr(row, field, raw.strip() if isinstance(raw, str) and raw.strip() else None)
            changes.append(field)

    if payload.welcome_template is not None:
        row.welcome_template = payload.welcome_template
        changes.append("welcome_template")
    if payload.renewal_template is not None:
        row.renewal_template = payload.renewal_template
        changes.append("renewal_template")

    if changes:
        await record_audit_log(
            db,
            action=AuditAction.MESSAGE_SETTINGS_UPDATED,
            actor=admin.email,
            details={"fields": changes},
        )

    await db.commit()
    await db.refresh(row)
    return MessageSettingsOut.model_validate(row)


@router.post("/settings/reset-templates", response_model=MessageSettingsOut)
async def reset_message_templates(
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
) -> MessageSettingsOut:
    row = await get_or_create_message_settings(db)
    row.welcome_template = DEFAULT_WELCOME_TEMPLATE
    row.renewal_template = DEFAULT_RENEWAL_TEMPLATE
    await record_audit_log(
        db,
        action=AuditAction.MESSAGE_SETTINGS_UPDATED,
        actor=admin.email,
        details={"action": "reset_default_templates"},
    )
    await db.commit()
    await db.refresh(row)
    return MessageSettingsOut.model_validate(row)
