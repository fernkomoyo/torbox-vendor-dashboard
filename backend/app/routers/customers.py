from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.database import get_db
from app.deps import get_current_admin, get_token_cipher, get_torbox_client
from app.models import (
    AddonTemplate,
    AuditAction,
    Customer,
    CustomerStatus,
    PaymentStatus,
    VendorSnapshot,
)
from app.schemas import (
    AddonUrlRequest,
    AddonUrlResponse,
    AdminUser,
    CustomerListOut,
    CustomerOut,
    CustomerProvisionRequest,
    CustomerProvisionResponse,
    CustomerRemoveRequest,
    CustomerRemoveResponse,
    CustomerUpdateRequest,
    RevealTokenResponse,
)
from app.services.addon_url import render_addon_urls
from app.services.crypto import TokenCipher, TokenDecryptionError
from app.services.rate_limiter import HourlyRateLimitExceeded
from app.services.sync_service import (
    derive_customer_status,
    record_audit_log,
    serialize_customer,
)
from app.services.torbox_vendor import TorBoxAPIError, TorBoxVendorClient

router = APIRouter(prefix="/api/customers", tags=["customers"])


async def _get_customer_or_404(db: AsyncSession, customer_id: uuid.UUID) -> Customer:
    result = await db.execute(select(Customer).where(Customer.id == customer_id))
    customer = result.scalar_one_or_none()
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found.")
    return customer


async def _resolve_template(
    db: AsyncSession, template_id: uuid.UUID | None, settings: Settings
) -> tuple[uuid.UUID | None, str, str]:
    if template_id is not None:
        res = await db.execute(select(AddonTemplate).where(AddonTemplate.id == template_id))
        tpl = res.scalar_one_or_none()
        if tpl is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Addon template not found."
            )
        return tpl.id, tpl.name, tpl.url_template

    res = await db.execute(
        select(AddonTemplate)
        .order_by(AddonTemplate.is_default.desc(), AddonTemplate.created_at.asc())
        .limit(1)
    )
    tpl = res.scalar_one_or_none()
    if tpl is not None:
        return tpl.id, tpl.name, tpl.url_template

    return None, settings.default_addon_template_name, settings.default_addon_manifest_template


@router.get("", response_model=CustomerListOut)
async def list_customers(
    search: str | None = Query(default=None, description="Search by name, email, Stremio email, or auth ID"),
    status_filter: CustomerStatus | None = Query(default=None, alias="status"),
    payment_status: PaymentStatus | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
    settings: Settings = Depends(get_settings),
) -> CustomerListOut:
    """List cached customers from DB (never hits TorBox API on page load)."""
    _ = admin
    query = select(Customer).order_by(Customer.created_at.desc())

    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.where(
            or_(
                Customer.full_name.ilike(term),
                Customer.email.ilike(term),
                Customer.stremio_email.ilike(term),
                Customer.torbox_auth_id.ilike(term),
            )
        )

    if payment_status is not None:
        query = query.where(Customer.payment_status == payment_status.value)

    result = await db.execute(query)
    customers = list(result.scalars().all())

    # Dynamically refresh status based on current time for accurate expiring_soon/expired filtering
    items: list[CustomerOut] = []
    for customer in customers:
        effective_status = derive_customer_status(
            customer.premium_expires_at,
            expiring_soon_days=settings.expiring_soon_days,
            current_status=customer.status,
        )
        if status_filter is not None and effective_status != status_filter.value:
            continue
        dto = serialize_customer(customer)
        dto.status = effective_status
        items.append(dto)

    return CustomerListOut(items=items, total=len(items))


@router.post("/provision", response_model=CustomerProvisionResponse, status_code=status.HTTP_201_CREATED)
async def provision_customer(
    payload: CustomerProvisionRequest,
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
    torbox_client: TorBoxVendorClient = Depends(get_torbox_client),
    cipher: TokenCipher = Depends(get_token_cipher),
    settings: Settings = Depends(get_settings),
) -> CustomerProvisionResponse:
    """
    One-click provisioning flow:
      1. POST /v1/api/vendors/registeruser (rate-limited at 15/hr & 1.1s spacing)
      2. GET /v1/api/vendors/getaccount?user_auth_id=... to fetch customer's api_token if not already returned
      3. Fernet-encrypt api_token and persist customer record in DB
      4. Render ready-to-use Stremio Addon Setup URL from chosen/default template
      5. Write sanitized audit logs and return one-time password + setup URL
    """
    normalized_email = str(payload.email).strip().lower()

    existing_res = await db.execute(select(Customer).where(Customer.email == normalized_email))
    existing = existing_res.scalar_one_or_none()
    if existing is not None and existing.status != CustomerStatus.REMOVED.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Customer with email '{normalized_email}' already exists in the dashboard.",
        )

    warnings: list[str] = []

    try:
        reg_result = await torbox_client.register_vendor_user(normalized_email)
    except HourlyRateLimitExceeded as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc
    except TorBoxAPIError as exc:
        raise HTTPException(
            status_code=exc.status_code if exc.status_code and 400 <= exc.status_code < 500 else status.HTTP_502_BAD_GATEWAY,
            detail=f"TorBox registration failed: {exc}",
        ) from exc

    auth_id = reg_result.auth_id
    api_token = reg_result.api_token
    plan_name = "Vendor Pool"
    premium_expires_at = None

    # Fallback lookup in /getaccounts if registeruser response didn't include auth_id
    if not auth_id:
        try:
            all_accounts = await torbox_client.get_vendor_accounts()
            for acc in all_accounts:
                if acc.email.lower() == normalized_email:
                    auth_id = acc.auth_id
                    plan_name = acc.plan_name or plan_name
                    premium_expires_at = acc.premium_expires_at
                    break
        except TorBoxAPIError as exc:
            warnings.append(f"User registered, but listing accounts to resolve auth_id failed: {exc}")

    # Fetch full user details (including api_token) using /getaccount?user_auth_id=...
    if auth_id and not api_token:
        try:
            detail = await torbox_client.get_vendor_account_by_id(auth_id)
            api_token = detail.api_token
            plan_name = detail.plan_name or plan_name
            premium_expires_at = detail.premium_expires_at or premium_expires_at
        except TorBoxAPIError as exc:
            warnings.append(
                f"User registered in TorBox, but fetching api_token failed ({exc}). "
                "Use 'Refresh Token' in customer details to retry."
            )

    # Pull fallback plan/paid_until from cached vendor snapshot if TorBox didn't return them yet
    snapshot_res = await db.execute(select(VendorSnapshot).order_by(VendorSnapshot.id.asc()).limit(1))
    snapshot = snapshot_res.scalar_one_or_none()
    if snapshot is not None:
        if plan_name == "Vendor Pool" and snapshot.plan_name:
            plan_name = snapshot.plan_name
        if premium_expires_at is None:
            premium_expires_at = snapshot.paid_until
        # Optimistically increment cached current_users so overview reflects the new seat immediately
        if snapshot.current_users < snapshot.users_allowed or snapshot.users_allowed == 0:
            snapshot.current_users += 1

    encrypted_token = cipher.encrypt(api_token) if api_token else None
    derived_status = derive_customer_status(
        premium_expires_at,
        expiring_soon_days=settings.expiring_soon_days,
    )

    if existing is not None:
        # Re-activate previously removed local record
        customer = existing
        customer.full_name = payload.full_name.strip()
        customer.torbox_auth_id = auth_id
        customer.encrypted_torbox_api_token = encrypted_token
        customer.stremio_email = str(payload.stremio_email).lower() if payload.stremio_email else None
        customer.stremio_notes = payload.stremio_notes
        customer.plan_name = plan_name
        customer.status = derived_status
        customer.premium_expires_at = premium_expires_at
        customer.payment_status = payload.payment_status.value
        customer.notes = payload.notes
    else:
        customer = Customer(
            full_name=payload.full_name.strip(),
            email=normalized_email,
            torbox_auth_id=auth_id,
            encrypted_torbox_api_token=encrypted_token,
            stremio_email=str(payload.stremio_email).lower() if payload.stremio_email else None,
            stremio_notes=payload.stremio_notes,
            plan_name=plan_name,
            status=derived_status,
            premium_expires_at=premium_expires_at,
            payment_status=payload.payment_status.value,
            notes=payload.notes,
        )
        db.add(customer)

    await db.flush()

    await record_audit_log(
        db,
        action=AuditAction.USER_REGISTERED,
        actor=admin.email,
        target_customer_id=customer.id,
        target_email=customer.email,
        details={
            "torbox_auth_id": auth_id,
            "account_existed": reg_result.account_existed,
            "payment_status": payload.payment_status.value,
            "token_stored": bool(encrypted_token),
        },
    )

    addon_setup_url: str | None = None
    stremio_deep_link: str | None = None
    template_name: str | None = None

    if api_token:
        tpl_id, tpl_name, tpl_url = await _resolve_template(db, payload.template_id, settings)
        addon_setup_url, stremio_deep_link = render_addon_urls(
            tpl_url,
            api_token=api_token,
            email=customer.email,
            stremio_email=customer.stremio_email,
        )
        template_name = tpl_name
        await record_audit_log(
            db,
            action=AuditAction.ADDON_URL_GENERATED,
            actor=admin.email,
            target_customer_id=customer.id,
            target_email=customer.email,
            details={"template_id": str(tpl_id) if tpl_id else None, "template_name": tpl_name},
        )

    await db.commit()
    await db.refresh(customer)

    return CustomerProvisionResponse(
        customer=serialize_customer(customer),
        generated_password=reg_result.password,
        account_existed=reg_result.account_existed,
        addon_setup_url=addon_setup_url,
        stremio_deep_link=stremio_deep_link,
        template_name=template_name,
        warnings=warnings,
    )


@router.get("/{customer_id}", response_model=CustomerOut)
async def get_customer(
    customer_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
    settings: Settings = Depends(get_settings),
) -> CustomerOut:
    _ = admin
    customer = await _get_customer_or_404(db, customer_id)
    dto = serialize_customer(customer)
    dto.status = derive_customer_status(
        customer.premium_expires_at,
        expiring_soon_days=settings.expiring_soon_days,
        current_status=customer.status,
    )
    return dto


@router.patch("/{customer_id}", response_model=CustomerOut)
async def update_customer(
    customer_id: uuid.UUID,
    payload: CustomerUpdateRequest,
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
) -> CustomerOut:
    customer = await _get_customer_or_404(db, customer_id)
    changes: dict[str, object] = {}

    if payload.full_name is not None:
        customer.full_name = payload.full_name.strip()
        changes["full_name"] = customer.full_name
    if "stremio_email" in payload.model_fields_set:
        customer.stremio_email = str(payload.stremio_email).lower() if payload.stremio_email else None
        changes["stremio_email"] = customer.stremio_email
    if "stremio_notes" in payload.model_fields_set:
        customer.stremio_notes = payload.stremio_notes
        changes["stremio_notes"] = "updated"
    if payload.payment_status is not None:
        customer.payment_status = payload.payment_status.value
        changes["payment_status"] = customer.payment_status
    if payload.status is not None:
        customer.status = payload.status.value
        changes["status"] = customer.status
    if "notes" in payload.model_fields_set:
        customer.notes = payload.notes
        changes["notes"] = "updated"

    if changes:
        await record_audit_log(
            db,
            action=AuditAction.CUSTOMER_UPDATED,
            actor=admin.email,
            target_customer_id=customer.id,
            target_email=customer.email,
            details={"fields": list(changes.keys()), **changes},
        )

    await db.commit()
    await db.refresh(customer)
    return serialize_customer(customer)


@router.post("/{customer_id}/mark-paid", response_model=CustomerOut)
async def mark_customer_paid(
    customer_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
) -> CustomerOut:
    customer = await _get_customer_or_404(db, customer_id)
    previous = customer.payment_status
    customer.payment_status = PaymentStatus.PAID.value
    await record_audit_log(
        db,
        action=AuditAction.CUSTOMER_UPDATED,
        actor=admin.email,
        target_customer_id=customer.id,
        target_email=customer.email,
        details={"payment_status_from": previous, "payment_status_to": PaymentStatus.PAID.value},
    )
    await db.commit()
    await db.refresh(customer)
    return serialize_customer(customer)


@router.post("/{customer_id}/refresh-token", response_model=CustomerOut)
async def refresh_customer_token(
    customer_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
    torbox_client: TorBoxVendorClient = Depends(get_torbox_client),
    cipher: TokenCipher = Depends(get_token_cipher),
    settings: Settings = Depends(get_settings),
) -> CustomerOut:
    """Fetch a single customer's TorBox api_token via /getaccount, encrypt it, and store it."""
    customer = await _get_customer_or_404(db, customer_id)
    if not customer.torbox_auth_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Customer does not have a TorBox auth_id. Run Sync with TorBox first.",
        )

    try:
        detail = await torbox_client.get_vendor_account_by_id(customer.torbox_auth_id)
    except TorBoxAPIError as exc:
        raise HTTPException(
            status_code=exc.status_code if exc.status_code and 400 <= exc.status_code < 500 else status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to fetch TorBox account: {exc}",
        ) from exc

    if not detail.api_token:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="TorBox /getaccount response did not include an api_token.",
        )

    customer.encrypted_torbox_api_token = cipher.encrypt(detail.api_token)
    if detail.plan_name:
        customer.plan_name = detail.plan_name
    if detail.premium_expires_at:
        customer.premium_expires_at = detail.premium_expires_at
        customer.status = derive_customer_status(
            detail.premium_expires_at,
            expiring_soon_days=settings.expiring_soon_days,
            current_status=customer.status,
        )

    await record_audit_log(
        db,
        action=AuditAction.TOKEN_FETCHED,
        actor=admin.email,
        target_customer_id=customer.id,
        target_email=customer.email,
        details={"source": "torbox_getaccount_refresh", "revealed_to_client": False},
    )
    await db.commit()
    await db.refresh(customer)
    return serialize_customer(customer)


@router.post("/{customer_id}/addon-url", response_model=AddonUrlResponse)
async def generate_customer_addon_url(
    customer_id: uuid.UUID,
    payload: AddonUrlRequest | None = None,
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
    torbox_client: TorBoxVendorClient = Depends(get_torbox_client),
    cipher: TokenCipher = Depends(get_token_cipher),
    settings: Settings = Depends(get_settings),
) -> AddonUrlResponse:
    """
    Generate a personalized Stremio addon manifest URL using the customer's decrypted api_token.
    If the token isn't cached yet, fetches it from TorBox /getaccount once and caches it encrypted.
    """
    customer = await _get_customer_or_404(db, customer_id)

    api_token: str | None = None
    if customer.encrypted_torbox_api_token:
        try:
            api_token = cipher.decrypt(customer.encrypted_torbox_api_token)
        except TokenDecryptionError as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=str(exc),
            ) from exc
    elif customer.torbox_auth_id:
        try:
            detail = await torbox_client.get_vendor_account_by_id(customer.torbox_auth_id)
            if detail.api_token:
                api_token = detail.api_token
                customer.encrypted_torbox_api_token = cipher.encrypt(api_token)
                await record_audit_log(
                    db,
                    action=AuditAction.TOKEN_FETCHED,
                    actor=admin.email,
                    target_customer_id=customer.id,
                    target_email=customer.email,
                    details={"source": "lazy_fetch_for_addon_url", "revealed_to_client": False},
                )
        except TorBoxAPIError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Customer token not cached and TorBox lookup failed: {exc}",
            ) from exc

    if not api_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No TorBox api_token available for this customer. Ensure they are linked and synced.",
        )

    tpl_id, tpl_name, tpl_url = await _resolve_template(
        db, payload.template_id if payload else None, settings
    )
    manifest_url, stremio_link = render_addon_urls(
        tpl_url,
        api_token=api_token,
        email=customer.email,
        stremio_email=customer.stremio_email,
    )

    await record_audit_log(
        db,
        action=AuditAction.ADDON_URL_GENERATED,
        actor=admin.email,
        target_customer_id=customer.id,
        target_email=customer.email,
        details={"template_id": str(tpl_id) if tpl_id else None, "template_name": tpl_name},
    )
    await db.commit()

    return AddonUrlResponse(
        customer_id=customer.id,
        template_id=tpl_id,
        template_name=tpl_name,
        manifest_url=manifest_url,
        stremio_deep_link=stremio_link,
    )


@router.post("/{customer_id}/reveal-token", response_model=RevealTokenResponse)
async def reveal_customer_token(
    customer_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
    torbox_client: TorBoxVendorClient = Depends(get_torbox_client),
    cipher: TokenCipher = Depends(get_token_cipher),
) -> RevealTokenResponse:
    """
    Protected one-time reveal endpoint.
    Decrypts (or fetches & caches) a single customer's raw TorBox api_token and logs TOKEN_FETCHED.
    """
    customer = await _get_customer_or_404(db, customer_id)

    api_token: str | None = None
    source = "encrypted_db_cache"

    if customer.encrypted_torbox_api_token:
        try:
            api_token = cipher.decrypt(customer.encrypted_torbox_api_token)
        except TokenDecryptionError as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=str(exc),
            ) from exc
    elif customer.torbox_auth_id:
        try:
            detail = await torbox_client.get_vendor_account_by_id(customer.torbox_auth_id)
            if detail.api_token:
                api_token = detail.api_token
                customer.encrypted_torbox_api_token = cipher.encrypt(api_token)
                source = "torbox_getaccount"
        except TorBoxAPIError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Failed to fetch token from TorBox: {exc}",
            ) from exc

    if not api_token:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No TorBox api_token is available for this customer.",
        )

    await record_audit_log(
        db,
        action=AuditAction.TOKEN_FETCHED,
        actor=admin.email,
        target_customer_id=customer.id,
        target_email=customer.email,
        details={"source": source, "revealed_to_client": True},
    )
    await db.commit()

    return RevealTokenResponse(
        customer_id=customer.id,
        torbox_auth_id=customer.torbox_auth_id,
        api_token=api_token,
    )


@router.post("/{customer_id}/remove", response_model=CustomerRemoveResponse)
async def remove_customer(
    customer_id: uuid.UUID,
    payload: CustomerRemoveRequest | None = None,
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
    torbox_client: TorBoxVendorClient = Depends(get_torbox_client),
) -> CustomerRemoveResponse:
    """Unlink/remove customer from TorBox vendor pool (configurable endpoint) and mark removed locally."""
    customer = await _get_customer_or_404(db, customer_id)
    req = payload or CustomerRemoveRequest()

    unlinked = False
    detail_msg = "Customer marked as removed in dashboard."

    if req.unlink_in_torbox and customer.torbox_auth_id:
        try:
            await torbox_client.remove_vendor_user(customer.torbox_auth_id)
            unlinked = True
            detail_msg = "Customer unlinked from TorBox vendor pool and marked as removed."
        except HourlyRateLimitExceeded as exc:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=str(exc),
                headers={"Retry-After": str(exc.retry_after_seconds)},
            ) from exc
        except TorBoxAPIError as exc:
            raise HTTPException(
                status_code=exc.status_code if exc.status_code and 400 <= exc.status_code < 500 else status.HTTP_502_BAD_GATEWAY,
                detail=f"TorBox unlink failed ({exc}). You can retry or uncheck 'Unlink in TorBox' to mark removed locally.",
            ) from exc

    was_active = customer.status != CustomerStatus.REMOVED.value
    customer.status = CustomerStatus.REMOVED.value
    # Clear cached API token once removed to minimize sensitive data retention
    customer.encrypted_torbox_api_token = None

    if was_active:
        snapshot_res = await db.execute(select(VendorSnapshot).order_by(VendorSnapshot.id.asc()).limit(1))
        snapshot = snapshot_res.scalar_one_or_none()
        if snapshot is not None and snapshot.current_users > 0:
            snapshot.current_users -= 1

    await record_audit_log(
        db,
        action=AuditAction.USER_REMOVED,
        actor=admin.email,
        target_customer_id=customer.id,
        target_email=customer.email,
        details={
            "torbox_auth_id": customer.torbox_auth_id,
            "unlinked_in_torbox": unlinked,
            "reason": req.reason,
        },
    )
    await db.commit()
    await db.refresh(customer)

    return CustomerRemoveResponse(
        customer=serialize_customer(customer),
        unlinked_in_torbox=unlinked,
        detail=detail_msg,
    )
