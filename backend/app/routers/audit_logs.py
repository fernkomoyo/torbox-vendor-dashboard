from __future__ import annotations

import math

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_admin
from app.models import AuditAction, AuditLog
from app.schemas import AdminUser, AuditLogOut, AuditLogPageOut

router = APIRouter(prefix="/api/audit-logs", tags=["audit-logs"])


@router.get("", response_model=AuditLogPageOut)
async def list_audit_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=5, le=100),
    action: AuditAction | None = Query(default=None),
    search: str | None = Query(default=None, description="Filter by target email or actor"),
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
) -> AuditLogPageOut:
    _ = admin
    base_query = select(AuditLog)
    count_query = select(func.count()).select_from(AuditLog)

    if action is not None:
        base_query = base_query.where(AuditLog.action == action.value)
        count_query = count_query.where(AuditLog.action == action.value)

    if search and search.strip():
        term = f"%{search.strip()}%"
        condition = (AuditLog.target_email.ilike(term)) | (AuditLog.actor.ilike(term))
        base_query = base_query.where(condition)
        count_query = count_query.where(condition)

    total = int((await db.execute(count_query)).scalar_one() or 0)
    total_pages = max(1, math.ceil(total / page_size))

    rows_res = await db.execute(
        base_query.order_by(AuditLog.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = [AuditLogOut.model_validate(row) for row in rows_res.scalars().all()]

    return AuditLogPageOut(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )
