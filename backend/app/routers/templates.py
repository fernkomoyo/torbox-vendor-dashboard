from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_admin
from app.models import AddonTemplate, AuditAction
from app.schemas import (
    AddonTemplateCreate,
    AddonTemplateOut,
    AddonTemplateUpdate,
    AdminUser,
)
from app.services.sync_service import record_audit_log

router = APIRouter(prefix="/api/templates", tags=["templates"])


@router.get("", response_model=list[AddonTemplateOut])
async def list_templates(
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
) -> list[AddonTemplateOut]:
    _ = admin
    res = await db.execute(
        select(AddonTemplate).order_by(AddonTemplate.is_default.desc(), AddonTemplate.name.asc())
    )
    return [AddonTemplateOut.model_validate(item) for item in res.scalars().all()]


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

    if payload.is_default:
        await db.execute(update(AddonTemplate).values(is_default=False))

    template = AddonTemplate(
        name=payload.name.strip(),
        description=payload.description,
        url_template=payload.url_template,
        is_default=payload.is_default,
    )
    db.add(template)
    await db.flush()

    await record_audit_log(
        db,
        action=AuditAction.TEMPLATE_UPDATED,
        actor=admin.email,
        details={"event": "created", "template_id": str(template.id), "name": template.name},
    )
    await db.commit()
    await db.refresh(template)
    return AddonTemplateOut.model_validate(template)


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
    if payload.url_template is not None:
        template.url_template = payload.url_template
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
        details={"event": "updated", "template_id": str(template.id), "name": template.name},
    )
    await db.commit()
    await db.refresh(template)
    return AddonTemplateOut.model_validate(template)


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
