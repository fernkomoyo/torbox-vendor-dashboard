from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.database import get_db
from app.deps import (
    get_aiostreams_client,
    get_current_admin,
    get_token_cipher,
    get_torbox_client,
)
from app.models import (
    AddonTemplate,
    AuditAction,
    BillingCycle,
    Customer,
    CustomerStatus,
    Payment,
    PaymentMethod,
    PaymentStatus,
    TemplateType,
    VendorSnapshot,
    utcnow,
)
from app.schemas import (
    AddonUrlRequest,
    AddonUrlResponse,
    AdminUser,
    CustomerListOut,
    CustomerOut,
    CustomerPaymentsOut,
    CustomerProvisionRequest,
    CustomerProvisionResponse,
    CustomerRemoveRequest,
    CustomerRemoveResponse,
    CustomerUpdateRequest,
    PaymentCreateRequest,
    PaymentOut,
    PaymentRecordResponse,
    RevealTokenResponse,
)
from app.services.addon_url import render_addon_urls
from app.services.aiostreams import (
    AIOStreamsAPIError,
    AIOStreamsClient,
    normalize_instance_url,
)
from app.services.billing import (
    advance_due_date,
    cycle_to_months,
    effective_price_cents,
    ensure_utc,
    get_or_create_billing_settings,
)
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
) -> tuple[uuid.UUID | None, str, str, str, dict | None]:
    """Returns (id, name, template_type, url_template, config_json)."""
    if template_id is not None:
        res = await db.execute(select(AddonTemplate).where(AddonTemplate.id == template_id))
        tpl = res.scalar_one_or_none()
        if tpl is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Addon template not found."
            )
        return tpl.id, tpl.name, tpl.template_type, tpl.url_template, tpl.config_json

    res = await db.execute(
        select(AddonTemplate)
        .order_by(AddonTemplate.is_default.desc(), AddonTemplate.created_at.asc())
        .limit(1)
    )
    tpl = res.scalar_one_or_none()
    if tpl is not None:
        return tpl.id, tpl.name, tpl.template_type, tpl.url_template, tpl.config_json

    return (
        None,
        settings.default_addon_template_name,
        TemplateType.URL_TEMPLATE.value,
        settings.default_addon_manifest_template,
        None,
    )


def _to_stremio_deep_link(manifest_url: str) -> str:
    if manifest_url.startswith("stremio://"):
        return manifest_url
    if manifest_url.startswith("https://"):
        return "stremio://" + manifest_url[len("https://") :]
    if manifest_url.startswith("http://"):
        return "stremio://" + manifest_url[len("http://") :]
    return f"stremio://{manifest_url}"


async def _generate_or_provision_addon_url(
    db: AsyncSession,
    *,
    customer: Customer,
    api_token: str,
    template_id: uuid.UUID | None,
    force_update: bool,
    actor: str,
    aiostreams_client: AIOStreamsClient,
    cipher: TokenCipher,
    settings: Settings,
) -> AddonUrlResponse:
    tpl_id, tpl_name, tpl_type, tpl_url, tpl_json = await _resolve_template(
        db, template_id, settings
    )

    if tpl_type == TemplateType.AIOSTREAMS_CONFIG.value:
        if not tpl_json:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Selected AIOStreams template does not have a valid JSON configuration.",
            )
        target_instance = normalize_instance_url(tpl_url)
        same_instance = (
            bool(customer.aiostreams_uuid)
            and bool(customer.aiostreams_manifest_url)
            and normalize_instance_url(customer.aiostreams_instance_url or "") == target_instance
        )

        # Return existing AIOStreams manifest URL unless force_update is requested
        if same_instance and not force_update:
            manifest_url = customer.aiostreams_manifest_url or ""
            await record_audit_log(
                db,
                action=AuditAction.ADDON_URL_GENERATED,
                actor=actor,
                target_customer_id=customer.id,
                target_email=customer.email,
                details={
                    "template_id": str(tpl_id) if tpl_id else None,
                    "template_name": tpl_name,
                    "template_type": tpl_type,
                    "aiostreams_action": "cached",
                },
            )
            return AddonUrlResponse(
                customer_id=customer.id,
                template_id=tpl_id,
                template_name=tpl_name,
                template_type=tpl_type,
                manifest_url=manifest_url,
                stremio_deep_link=_to_stremio_deep_link(manifest_url),
                aiostreams_uuid=customer.aiostreams_uuid,
                aiostreams_action="cached",
            )

        # Update existing AIOStreams UUID in place when force_update=True and password is stored
        if same_instance and force_update and customer.encrypted_aiostreams_password:
            try:
                aio_password = cipher.decrypt(customer.encrypted_aiostreams_password)
                await aiostreams_client.update_user(
                    target_instance,
                    uuid=customer.aiostreams_uuid or "",
                    password=aio_password,
                    config_json=tpl_json,
                    torbox_api_token=api_token,
                )
            except TokenDecryptionError as exc:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=str(exc),
                ) from exc
            except AIOStreamsAPIError as exc:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail=str(exc),
                ) from exc

            manifest_url = customer.aiostreams_manifest_url or ""
            await record_audit_log(
                db,
                action=AuditAction.AIOSTREAMS_UPDATED,
                actor=actor,
                target_customer_id=customer.id,
                target_email=customer.email,
                details={
                    "template_id": str(tpl_id) if tpl_id else None,
                    "template_name": tpl_name,
                    "aiostreams_uuid": customer.aiostreams_uuid,
                    "instance_url": target_instance,
                },
            )
            return AddonUrlResponse(
                customer_id=customer.id,
                template_id=tpl_id,
                template_name=tpl_name,
                template_type=tpl_type,
                manifest_url=manifest_url,
                stremio_deep_link=_to_stremio_deep_link(manifest_url),
                aiostreams_uuid=customer.aiostreams_uuid,
                aiostreams_action="updated",
            )

        # Provision a brand-new AIOStreams user via POST /api/v1/user
        try:
            profile = await aiostreams_client.create_user(
                target_instance,
                config_json=tpl_json,
                torbox_api_token=api_token,
            )
        except AIOStreamsAPIError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=str(exc),
            ) from exc

        customer.aiostreams_uuid = profile.uuid
        customer.aiostreams_instance_url = profile.instance_url
        customer.encrypted_aiostreams_password = cipher.encrypt(profile.password)
        customer.aiostreams_manifest_url = profile.manifest_url

        await record_audit_log(
            db,
            action=AuditAction.AIOSTREAMS_PROVISIONED,
            actor=actor,
            target_customer_id=customer.id,
            target_email=customer.email,
            details={
                "template_id": str(tpl_id) if tpl_id else None,
                "template_name": tpl_name,
                "aiostreams_uuid": profile.uuid,
                "instance_url": profile.instance_url,
            },
        )
        return AddonUrlResponse(
            customer_id=customer.id,
            template_id=tpl_id,
            template_name=tpl_name,
            template_type=tpl_type,
            manifest_url=profile.manifest_url,
            stremio_deep_link=profile.stremio_deep_link,
            aiostreams_uuid=profile.uuid,
            aiostreams_action="created",
        )

    # Standard URL template (Torrentio, TorBox Official Addon, etc.)
    manifest_url, stremio_link = render_addon_urls(
        tpl_url,
        api_token=api_token,
        email=customer.email,
        stremio_email=customer.stremio_email,
    )
    await record_audit_log(
        db,
        action=AuditAction.ADDON_URL_GENERATED,
        actor=actor,
        target_customer_id=customer.id,
        target_email=customer.email,
        details={
            "template_id": str(tpl_id) if tpl_id else None,
            "template_name": tpl_name,
            "template_type": tpl_type,
        },
    )
    return AddonUrlResponse(
        customer_id=customer.id,
        template_id=tpl_id,
        template_name=tpl_name,
        template_type=tpl_type,
        manifest_url=manifest_url,
        stremio_deep_link=stremio_link,
    )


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

    billing_settings = await get_or_create_billing_settings(db)
    await db.commit()

    result = await db.execute(query)
    customers = list(result.scalars().all())

    items: list[CustomerOut] = []
    for customer in customers:
        effective_status = derive_customer_status(
            customer.premium_expires_at,
            expiring_soon_days=settings.expiring_soon_days,
            current_status=customer.status,
        )
        if status_filter is not None and effective_status != status_filter.value:
            continue
        dto = serialize_customer(
            customer,
            default_price_cents=billing_settings.default_customer_price_cents,
            grace_period_days=billing_settings.grace_period_days,
            effective_status=effective_status,
        )
        if payment_status is not None and dto.payment_status != payment_status.value:
            continue
        items.append(dto)

    return CustomerListOut(items=items, total=len(items))


@router.post("/provision", response_model=CustomerProvisionResponse, status_code=status.HTTP_201_CREATED)
async def provision_customer(
    payload: CustomerProvisionRequest,
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
    torbox_client: TorBoxVendorClient = Depends(get_torbox_client),
    aiostreams_client: AIOStreamsClient = Depends(get_aiostreams_client),
    cipher: TokenCipher = Depends(get_token_cipher),
    settings: Settings = Depends(get_settings),
) -> CustomerProvisionResponse:
    """
    One-click provisioning flow:
      1. POST /v1/api/vendors/registeruser (rate-limited at 15/hr & 1.1s spacing)
      2. GET /v1/api/vendors/getaccount?user_auth_id=... to fetch customer's api_token
      3. Fernet-encrypt api_token and persist customer record in DB
      4. Generate Stremio Addon URL (URL template OR AIOStreams POST /api/v1/user)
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

    snapshot_res = await db.execute(select(VendorSnapshot).order_by(VendorSnapshot.id.asc()).limit(1))
    snapshot = snapshot_res.scalar_one_or_none()
    if snapshot is not None:
        if plan_name == "Vendor Pool" and snapshot.plan_name:
            plan_name = snapshot.plan_name
        if premium_expires_at is None:
            premium_expires_at = snapshot.paid_until
        if snapshot.current_users < snapshot.users_allowed or snapshot.users_allowed == 0:
            snapshot.current_users += 1

    billing_settings = await get_or_create_billing_settings(db)
    encrypted_token = cipher.encrypt(api_token) if api_token else None
    derived_status = derive_customer_status(
        premium_expires_at,
        expiring_soon_days=settings.expiring_soon_days,
    )

    billing_cycle_val = payload.billing_cycle.value
    payment_status_val = payload.payment_status.value
    if billing_cycle_val == BillingCycle.COMPED.value or payment_status_val == PaymentStatus.COMPED.value:
        billing_cycle_val = BillingCycle.COMPED.value
        payment_status_val = PaymentStatus.COMPED.value

    resolved_price_cents = (
        0
        if billing_cycle_val == BillingCycle.COMPED.value
        else (
            payload.price_cents
            if payload.price_cents is not None
            else billing_settings.default_customer_price_cents
        )
    )
    resolved_method = payload.payment_method.value if payload.payment_method else None

    now_utc = utcnow()
    next_due = ensure_utc(payload.next_payment_due_at)
    if (
        next_due is None
        and billing_cycle_val != BillingCycle.COMPED.value
        and payment_status_val == PaymentStatus.PAID.value
    ):
        next_due = advance_due_date(None, cycle_to_months(billing_cycle_val), paid_at=now_utc)

    if existing is not None:
        customer = existing
        customer.full_name = payload.full_name.strip()
        customer.torbox_auth_id = auth_id
        customer.encrypted_torbox_api_token = encrypted_token
        customer.stremio_email = str(payload.stremio_email).lower() if payload.stremio_email else None
        customer.stremio_notes = payload.stremio_notes
        customer.plan_name = plan_name
        customer.status = derived_status
        customer.premium_expires_at = premium_expires_at
        customer.payment_status = payment_status_val
        customer.billing_cycle = billing_cycle_val
        customer.price_cents = resolved_price_cents
        customer.payment_method = resolved_method
        customer.next_payment_due_at = next_due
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
            payment_status=payment_status_val,
            billing_cycle=billing_cycle_val,
            price_cents=resolved_price_cents,
            payment_method=resolved_method,
            next_payment_due_at=next_due,
            notes=payload.notes,
        )
        db.add(customer)

    await db.flush()

    if (
        payload.record_initial_payment
        and payment_status_val == PaymentStatus.PAID.value
        and billing_cycle_val != BillingCycle.COMPED.value
        and resolved_price_cents > 0
    ):
        initial_payment = Payment(
            customer_id=customer.id,
            amount_cents=resolved_price_cents,
            payment_method=resolved_method or PaymentMethod.ZELLE.value,
            paid_at=now_utc,
            period_months=cycle_to_months(billing_cycle_val),
            notes="Initial signup payment",
            recorded_by=admin.email,
        )
        db.add(initial_payment)
        await record_audit_log(
            db,
            action=AuditAction.PAYMENT_RECORDED,
            actor=admin.email,
            target_customer_id=customer.id,
            target_email=customer.email,
            details={
                "amount_cents": resolved_price_cents,
                "payment_method": initial_payment.payment_method,
                "period_months": initial_payment.period_months,
                "source": "initial_provision",
            },
        )

    await record_audit_log(
        db,
        action=AuditAction.USER_REGISTERED,
        actor=admin.email,
        target_customer_id=customer.id,
        target_email=customer.email,
        details={
            "torbox_auth_id": auth_id,
            "account_existed": reg_result.account_existed,
            "payment_status": payment_status_val,
            "billing_cycle": billing_cycle_val,
            "price_cents": resolved_price_cents,
            "token_stored": bool(encrypted_token),
        },
    )

    addon_setup_url: str | None = None
    stremio_deep_link: str | None = None
    template_name: str | None = None

    if api_token:
        try:
            addon_res = await _generate_or_provision_addon_url(
                db,
                customer=customer,
                api_token=api_token,
                template_id=payload.template_id,
                force_update=False,
                actor=admin.email,
                aiostreams_client=aiostreams_client,
                cipher=cipher,
                settings=settings,
            )
            addon_setup_url = addon_res.manifest_url
            stremio_deep_link = addon_res.stremio_deep_link
            template_name = addon_res.template_name
        except HTTPException as exc:
            warnings.append(
                f"TorBox account created, but addon URL generation failed ({exc.detail}). "
                "You can retry from Customer Details."
            )

    await db.commit()
    await db.refresh(customer)

    return CustomerProvisionResponse(
        customer=serialize_customer(
            customer,
            default_price_cents=billing_settings.default_customer_price_cents,
            grace_period_days=billing_settings.grace_period_days,
        ),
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
    billing_settings = await get_or_create_billing_settings(db)
    await db.commit()
    eff_status = derive_customer_status(
        customer.premium_expires_at,
        expiring_soon_days=settings.expiring_soon_days,
        current_status=customer.status,
    )
    return serialize_customer(
        customer,
        default_price_cents=billing_settings.default_customer_price_cents,
        grace_period_days=billing_settings.grace_period_days,
        effective_status=eff_status,
    )


@router.patch("/{customer_id}", response_model=CustomerOut)
async def update_customer(
    customer_id: uuid.UUID,
    payload: CustomerUpdateRequest,
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
    settings: Settings = Depends(get_settings),
) -> CustomerOut:
    customer = await _get_customer_or_404(db, customer_id)
    billing_settings = await get_or_create_billing_settings(db)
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
    if payload.billing_cycle is not None:
        customer.billing_cycle = payload.billing_cycle.value
        changes["billing_cycle"] = customer.billing_cycle
        if payload.billing_cycle == BillingCycle.COMPED:
            customer.payment_status = PaymentStatus.COMPED.value
            customer.price_cents = 0
            customer.next_payment_due_at = None
        elif customer.payment_status == PaymentStatus.COMPED.value and payload.payment_status is None:
            customer.payment_status = PaymentStatus.PENDING.value
    if "price_cents" in payload.model_fields_set:
        customer.price_cents = payload.price_cents
        changes["price_cents"] = customer.price_cents
    if "payment_method" in payload.model_fields_set:
        customer.payment_method = payload.payment_method.value if payload.payment_method else None
        changes["payment_method"] = customer.payment_method
    if "next_payment_due_at" in payload.model_fields_set:
        customer.next_payment_due_at = ensure_utc(payload.next_payment_due_at)
        changes["next_payment_due_at"] = (
            customer.next_payment_due_at.isoformat() if customer.next_payment_due_at else None
        )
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
    eff_status = derive_customer_status(
        customer.premium_expires_at,
        expiring_soon_days=settings.expiring_soon_days,
        current_status=customer.status,
    )
    return serialize_customer(
        customer,
        default_price_cents=billing_settings.default_customer_price_cents,
        grace_period_days=billing_settings.grace_period_days,
        effective_status=eff_status,
    )


@router.get("/{customer_id}/payments", response_model=CustomerPaymentsOut)
async def list_customer_payments(
    customer_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
) -> CustomerPaymentsOut:
    _ = admin
    await _get_customer_or_404(db, customer_id)
    res = await db.execute(
        select(Payment)
        .where(Payment.customer_id == customer_id)
        .order_by(Payment.paid_at.desc(), Payment.created_at.desc())
    )
    payments = list(res.scalars().all())
    return CustomerPaymentsOut(
        items=[PaymentOut.model_validate(p) for p in payments],
        total_count=len(payments),
        total_paid_cents=sum(p.amount_cents for p in payments),
    )


@router.post(
    "/{customer_id}/payments",
    response_model=PaymentRecordResponse,
    status_code=status.HTTP_201_CREATED,
)
async def record_customer_payment(
    customer_id: uuid.UUID,
    payload: PaymentCreateRequest | None = None,
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
    settings: Settings = Depends(get_settings),
) -> PaymentRecordResponse:
    """Record a payment in the ledger, mark customer Paid, and advance next_payment_due_at."""
    customer = await _get_customer_or_404(db, customer_id)
    billing_settings = await get_or_create_billing_settings(db)
    req = payload or PaymentCreateRequest()

    amount = (
        req.amount_cents
        if req.amount_cents is not None
        else effective_price_cents(customer, billing_settings.default_customer_price_cents)
    )
    method = (
        req.payment_method.value
        if req.payment_method is not None
        else (customer.payment_method or PaymentMethod.ZELLE.value)
    )
    paid_at = ensure_utc(req.paid_at) or utcnow()
    months = (
        req.period_months
        if req.period_months is not None
        else cycle_to_months(customer.billing_cycle)
    )

    payment = Payment(
        customer_id=customer.id,
        amount_cents=amount,
        payment_method=method,
        paid_at=paid_at,
        period_months=months if months > 0 else None,
        notes=req.notes.strip() if req.notes and req.notes.strip() else None,
        recorded_by=admin.email,
    )
    db.add(payment)

    previous_due = customer.next_payment_due_at
    if customer.billing_cycle != BillingCycle.COMPED.value:
        customer.payment_status = PaymentStatus.PAID.value
        if not customer.payment_method:
            customer.payment_method = method
        if req.advance_due_date and months > 0:
            customer.next_payment_due_at = advance_due_date(
                customer.next_payment_due_at,
                months,
                paid_at=paid_at,
            )

    await db.flush()
    await record_audit_log(
        db,
        action=AuditAction.PAYMENT_RECORDED,
        actor=admin.email,
        target_customer_id=customer.id,
        target_email=customer.email,
        details={
            "payment_id": str(payment.id),
            "amount_cents": amount,
            "payment_method": method,
            "period_months": payment.period_months,
            "previous_due_at": previous_due.isoformat() if previous_due else None,
            "next_payment_due_at": (
                customer.next_payment_due_at.isoformat() if customer.next_payment_due_at else None
            ),
        },
    )
    await db.commit()
    await db.refresh(payment)
    await db.refresh(customer)

    eff_status = derive_customer_status(
        customer.premium_expires_at,
        expiring_soon_days=settings.expiring_soon_days,
        current_status=customer.status,
    )
    return PaymentRecordResponse(
        payment=PaymentOut.model_validate(payment),
        customer=serialize_customer(
            customer,
            default_price_cents=billing_settings.default_customer_price_cents,
            grace_period_days=billing_settings.grace_period_days,
            effective_status=eff_status,
        ),
    )


@router.delete(
    "/{customer_id}/payments/{payment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_customer_payment(
    customer_id: uuid.UUID,
    payment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
) -> None:
    customer = await _get_customer_or_404(db, customer_id)
    res = await db.execute(
        select(Payment).where(Payment.id == payment_id, Payment.customer_id == customer.id)
    )
    payment = res.scalar_one_or_none()
    if payment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment record not found.")

    details = {
        "payment_id": str(payment.id),
        "amount_cents": payment.amount_cents,
        "payment_method": payment.payment_method,
        "paid_at": payment.paid_at.isoformat() if payment.paid_at else None,
    }
    await db.delete(payment)
    await record_audit_log(
        db,
        action=AuditAction.PAYMENT_DELETED,
        actor=admin.email,
        target_customer_id=customer.id,
        target_email=customer.email,
        details=details,
    )
    await db.commit()


@router.post("/{customer_id}/mark-paid", response_model=CustomerOut)
async def mark_customer_paid(
    customer_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
    settings: Settings = Depends(get_settings),
) -> CustomerOut:
    customer = await _get_customer_or_404(db, customer_id)
    billing_settings = await get_or_create_billing_settings(db)
    previous = customer.payment_status
    customer.payment_status = PaymentStatus.PAID.value
    if customer.billing_cycle != BillingCycle.COMPED.value:
        months = cycle_to_months(customer.billing_cycle)
        if months > 0:
            now_utc = utcnow()
            due = ensure_utc(customer.next_payment_due_at)
            if due is None or due <= now_utc:
                customer.next_payment_due_at = advance_due_date(due, months, paid_at=now_utc)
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
    eff_status = derive_customer_status(
        customer.premium_expires_at,
        expiring_soon_days=settings.expiring_soon_days,
        current_status=customer.status,
    )
    return serialize_customer(
        customer,
        default_price_cents=billing_settings.default_customer_price_cents,
        grace_period_days=billing_settings.grace_period_days,
        effective_status=eff_status,
    )


@router.post("/{customer_id}/refresh-token", response_model=CustomerOut)
async def refresh_customer_token(
    customer_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
    torbox_client: TorBoxVendorClient = Depends(get_torbox_client),
    cipher: TokenCipher = Depends(get_token_cipher),
    settings: Settings = Depends(get_settings),
) -> CustomerOut:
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
    billing_settings = await get_or_create_billing_settings(db)
    await db.commit()
    await db.refresh(customer)
    return serialize_customer(
        customer,
        default_price_cents=billing_settings.default_customer_price_cents,
        grace_period_days=billing_settings.grace_period_days,
    )


@router.post("/{customer_id}/addon-url", response_model=AddonUrlResponse)
async def generate_customer_addon_url(
    customer_id: uuid.UUID,
    payload: AddonUrlRequest | None = None,
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
    torbox_client: TorBoxVendorClient = Depends(get_torbox_client),
    aiostreams_client: AIOStreamsClient = Depends(get_aiostreams_client),
    cipher: TokenCipher = Depends(get_token_cipher),
    settings: Settings = Depends(get_settings),
) -> AddonUrlResponse:
    """
    Generate or retrieve a personalized Stremio addon manifest URL for a customer.
    Supports both URL templates (Torrentio, TorBox Official) and AIOStreams v2 JSON configs.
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

    res = await _generate_or_provision_addon_url(
        db,
        customer=customer,
        api_token=api_token,
        template_id=payload.template_id if payload else None,
        force_update=payload.force_update if payload else False,
        actor=admin.email,
        aiostreams_client=aiostreams_client,
        cipher=cipher,
        settings=settings,
    )
    await db.commit()
    return res


@router.post("/{customer_id}/reveal-token", response_model=RevealTokenResponse)
async def reveal_customer_token(
    customer_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
    torbox_client: TorBoxVendorClient = Depends(get_torbox_client),
    cipher: TokenCipher = Depends(get_token_cipher),
) -> RevealTokenResponse:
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
    aiostreams_client: AIOStreamsClient = Depends(get_aiostreams_client),
    cipher: TokenCipher = Depends(get_token_cipher),
) -> CustomerRemoveResponse:
    """Unlink/remove customer from TorBox vendor pool, optionally delete their AIOStreams profile, and mark removed locally."""
    customer = await _get_customer_or_404(db, customer_id)
    req = payload or CustomerRemoveRequest()

    unlinked = False
    aiostreams_deleted = False
    detail_parts: list[str] = []

    if req.unlink_in_torbox and customer.torbox_auth_id:
        try:
            await torbox_client.remove_vendor_user(customer.torbox_auth_id)
            unlinked = True
            detail_parts.append("unlinked from TorBox")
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

    if (
        req.delete_aiostreams
        and customer.aiostreams_uuid
        and customer.aiostreams_instance_url
        and customer.encrypted_aiostreams_password
    ):
        try:
            aio_password = cipher.decrypt(customer.encrypted_aiostreams_password)
            await aiostreams_client.delete_user(
                customer.aiostreams_instance_url,
                uuid=customer.aiostreams_uuid,
                password=aio_password,
            )
            aiostreams_deleted = True
            detail_parts.append("deleted AIOStreams profile")
            await record_audit_log(
                db,
                action=AuditAction.AIOSTREAMS_DELETED,
                actor=admin.email,
                target_customer_id=customer.id,
                target_email=customer.email,
                details={
                    "aiostreams_uuid": customer.aiostreams_uuid,
                    "instance_url": customer.aiostreams_instance_url,
                },
            )
        except (TokenDecryptionError, AIOStreamsAPIError) as exc:
            detail_parts.append(f"AIOStreams delete skipped ({exc})")

    was_active = customer.status != CustomerStatus.REMOVED.value
    customer.status = CustomerStatus.REMOVED.value
    customer.encrypted_torbox_api_token = None
    customer.encrypted_aiostreams_password = None
    customer.aiostreams_manifest_url = None
    customer.aiostreams_uuid = None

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
            "aiostreams_deleted": aiostreams_deleted,
            "reason": req.reason,
        },
    )
    await db.commit()
    await db.refresh(customer)

    summary = (
        f"Customer marked removed ({', '.join(detail_parts)})."
        if detail_parts
        else "Customer marked as removed in dashboard."
    )
    return CustomerRemoveResponse(
        customer=serialize_customer(customer),
        unlinked_in_torbox=unlinked,
        aiostreams_deleted=aiostreams_deleted,
        detail=summary,
    )
