from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_aiostreams_client, get_current_admin, get_token_cipher
from app.models import AddonTemplate, AuditAction, Customer, CustomerStatus, TemplateType
from app.schemas import (
    AddonTemplateCreate,
    AddonTemplateOut,
    AddonTemplateUpdate,
    AdminUser,
    PushAIOStreamsResult,
)
from app.services.aiostreams import (
    AIOStreamsAPIError,
    AIOStreamsClient,
    normalize_instance_url,
    summarize_aiostreams_config,
)
from app.services.crypto import TokenCipher, TokenDecryptionError
from app.services.sync_service import record_audit_log

router = APIRouter(prefix="/api/templates", tags=["templates"])


def _serialize_template(item: AddonTemplate) -> AddonTemplateOut:
    return AddonTemplateOut(
        id=item.id,
        name=item.name,
        description=item.description,
        template_type=item.template_type,
        url_template=item.url_template,
        config_json=item.config_json,
        config_summary=(
            summarize_aiostreams_config(item.config_json)
            if item.template_type == TemplateType.AIOSTREAMS_CONFIG.value
            else None
        ),
        is_default=item.is_default,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def _validate_template_fields(
    template_type: str, url_template: str, config_json: dict | None
) -> tuple[str, dict | None]:
    trimmed = url_template.strip()
    if not (
        trimmed.startswith("https://")
        or trimmed.startswith("http://")
        or trimmed.startswith("stremio://")
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="URL must start with https://, http://, or stremio://.",
        )

    if template_type == TemplateType.URL_TEMPLATE.value:
        if "{api_token}" not in trimmed:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="URL template must include the {api_token} placeholder.",
            )
        return trimmed, None

    if template_type == TemplateType.STATIC_URL.value:
        if not trimmed.endswith("manifest.json"):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Static shared addon URL should end with /manifest.json.",
            )
        return trimmed, None

    if template_type == TemplateType.AIOSTREAMS_CONFIG.value:
        if not isinstance(config_json, dict) or len(config_json) == 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="AIOStreams template requires an exported AIOStreams JSON config object.",
            )
        return normalize_instance_url(trimmed), config_json

    raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail=f"Unsupported template_type '{template_type}'.",
    )


@router.get("", response_model=list[AddonTemplateOut])
async def list_templates(
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
) -> list[AddonTemplateOut]:
    _ = admin
    res = await db.execute(
        select(AddonTemplate).order_by(AddonTemplate.is_default.desc(), AddonTemplate.name.asc())
    )
    return [_serialize_template(item) for item in res.scalars().all()]


@router.post("", response_model=AddonTemplateOut, status_code=status.HTTP_201_CREATED)
async def create_template(
    payload: AddonTemplateCreate,
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
) -> AddonTemplateOut:
    existing = await db.execute(select(AddonTemplate).where(AddonTemplate.name == payload.name.strip()))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Template named '{payload.name}' already exists.",
        )

    clean_url, clean_json = _validate_template_fields(
        payload.template_type.value, payload.url_template, payload.config_json
    )

    if payload.is_default:
        await db.execute(update(AddonTemplate).values(is_default=False))

    template = AddonTemplate(
        name=payload.name.strip(),
        description=payload.description,
        template_type=payload.template_type.value,
        url_template=clean_url,
        config_json=clean_json,
        is_default=payload.is_default,
    )
    db.add(template)
    await db.flush()

    await record_audit_log(
        db,
        action=AuditAction.TEMPLATE_UPDATED,
        actor=admin.email,
        details={
            "event": "created",
            "template_id": str(template.id),
            "name": template.name,
            "template_type": template.template_type,
        },
    )
    await db.commit()
    await db.refresh(template)
    return _serialize_template(template)


@router.patch("/{template_id}", response_model=AddonTemplateOut)
async def update_template(
    template_id: uuid.UUID,
    payload: AddonTemplateUpdate,
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
) -> AddonTemplateOut:
    res = await db.execute(select(AddonTemplate).where(AddonTemplate.id == template_id))
    template = res.scalar_one_or_none()
    if template is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Addon template not found.")

    if payload.name is not None and payload.name.strip() != template.name:
        dup = await db.execute(select(AddonTemplate).where(AddonTemplate.name == payload.name.strip()))
        if dup.scalar_one_or_none() is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Template named '{payload.name}' already exists.",
            )
        template.name = payload.name.strip()

    if "description" in payload.model_fields_set:
        template.description = payload.description

    next_type = payload.template_type.value if payload.template_type is not None else template.template_type
    next_url = payload.url_template if payload.url_template is not None else template.url_template
    next_json = (
        payload.config_json
        if "config_json" in payload.model_fields_set
        else template.config_json
    )

    clean_url, clean_json = _validate_template_fields(next_type, next_url, next_json)
    template.template_type = next_type
    template.url_template = clean_url
    template.config_json = clean_json

    if payload.is_default is True:
        await db.execute(
            update(AddonTemplate).where(AddonTemplate.id != template_id).values(is_default=False)
        )
        template.is_default = True
    elif payload.is_default is False:
        template.is_default = False

    await record_audit_log(
        db,
        action=AuditAction.TEMPLATE_UPDATED,
        actor=admin.email,
        details={
            "event": "updated",
            "template_id": str(template.id),
            "name": template.name,
            "template_type": template.template_type,
        },
    )
    await db.commit()
    await db.refresh(template)
    return _serialize_template(template)


@router.post("/{template_id}/push-all", response_model=PushAIOStreamsResult)
async def push_aiostreams_template_to_all(
    template_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
    aiostreams_client: AIOStreamsClient = Depends(get_aiostreams_client),
    cipher: TokenCipher = Depends(get_token_cipher),
) -> PushAIOStreamsResult:
    """
    Push an updated AIOStreams master JSON config to every active customer who already
    has an AIOStreams UUID on this instance (via PUT /api/v1/user), keeping their existing
    Stremio install links intact without requiring them to reinstall.
    """
    res = await db.execute(select(AddonTemplate).where(AddonTemplate.id == template_id))
    template = res.scalar_one_or_none()
    if template is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Addon template not found.")
    if template.template_type != TemplateType.AIOSTREAMS_CONFIG.value or not template.config_json:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Bulk push is only supported for AIOStreams JSON config templates.",
        )

    target_instance = normalize_instance_url(template.url_template)
    cust_res = await db.execute(
        select(Customer).where(
            Customer.status != CustomerStatus.REMOVED.value,
            Customer.aiostreams_uuid.is_not(None),
            Customer.encrypted_aiostreams_password.is_not(None),
            Customer.encrypted_torbox_api_token.is_not(None),
        )
    )
    customers = [
        c
        for c in cust_res.scalars().all()
        if normalize_instance_url(c.aiostreams_instance_url or "") == target_instance
    ]

    updated_count = 0
    failed_count = 0
    errors: list[str] = []

    for customer in customers:
        try:
            api_token = cipher.decrypt(customer.encrypted_torbox_api_token or "")
            aio_password = cipher.decrypt(customer.encrypted_aiostreams_password or "")
            await aiostreams_client.update_user(
                target_instance,
                uuid=customer.aiostreams_uuid or "",
                password=aio_password,
                config_json=template.config_json,
                torbox_api_token=api_token,
            )
            await record_audit_log(
                db,
                action=AuditAction.AIOSTREAMS_UPDATED,
                actor=admin.email,
                target_customer_id=customer.id,
                target_email=customer.email,
                details={
                    "template_id": str(template.id),
                    "template_name": template.name,
                    "aiostreams_uuid": customer.aiostreams_uuid,
                    "bulk_push": True,
                },
            )
            updated_count += 1
        except (TokenDecryptionError, AIOStreamsAPIError) as exc:
            failed_count += 1
            errors.append(f"{customer.email}: {exc}")

    await db.commit()
    return PushAIOStreamsResult(
        template_id=template.id,
        template_name=template.name,
        updated_count=updated_count,
        failed_count=failed_count,
        errors=errors,
    )


@router.delete("/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_template(
    template_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
) -> None:
    res = await db.execute(select(AddonTemplate).where(AddonTemplate.id == template_id))
    template = res.scalar_one_or_none()
    if template is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Addon template not found.")

    was_default = template.is_default
    name = template.name
    await db.delete(template)
    await db.flush()

    if was_default:
        next_res = await db.execute(
            select(AddonTemplate).order_by(AddonTemplate.created_at.asc()).limit(1)
        )
        next_tpl = next_res.scalar_one_or_none()
        if next_tpl is not None:
            next_tpl.is_default = True

    await record_audit_log(
        db,
        action=AuditAction.TEMPLATE_UPDATED,
        actor=admin.email,
        details={"event": "deleted", "template_id": str(template_id), "name": name},
    )
    await db.commit()
