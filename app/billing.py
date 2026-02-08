import logging
from fastapi import APIRouter, Request, Depends, HTTPException, Header
from fastapi.responses import RedirectResponse, JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
import stripe

from app.config import settings
from app.database import get_db
from app.auth import require_user
from app.models import User, PlanTier

logger = logging.getLogger(__name__)
router = APIRouter()
stripe.api_key = settings.STRIPE_SECRET_KEY


@router.post("/billing/checkout")
async def create_checkout(request: Request, user: User = Depends(require_user), db: AsyncSession = Depends(get_db)):
    form = await request.form()
    plan = form.get("plan", "starter")
    price_id = settings.STRIPE_PRICE_STARTER if plan == "starter" else settings.STRIPE_PRICE_PRO
    if not price_id:
        raise HTTPException(400, "Stripe not configured")
    try:
        if not user.stripe_customer_id:
            customer = stripe.Customer.create(email=user.email)
            result = await db.execute(select(User).where(User.id == user.id))
            u = result.scalar_one()
            u.stripe_customer_id = customer.id
            await db.commit()
            customer_id = customer.id
        else:
            customer_id = user.stripe_customer_id
        session = stripe.checkout.Session.create(
            customer=customer_id,
            line_items=[{"price": price_id, "quantity": 1}],
            mode="subscription",
            success_url=f"{settings.BASE_URL}/settings?billing=success",
            cancel_url=f"{settings.BASE_URL}/settings?billing=cancel",
        )
        return RedirectResponse(session.url, status_code=303)
    except Exception as e:
        logger.error(f"Stripe checkout error: {e}")
        raise HTTPException(500, "Billing error")


@router.post("/billing/webhook")
async def stripe_webhook(request: Request, db: AsyncSession = Depends(get_db)):
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature", "")
    try:
        event = stripe.Webhook.construct_event(payload, sig_header, settings.STRIPE_WEBHOOK_SECRET)
    except (ValueError, stripe.error.SignatureVerificationError) as e:
        logger.error(f"Webhook signature error: {e}")
        raise HTTPException(400, "Invalid signature")
    if event["type"] == "checkout.session.completed":
        session = event["data"]["object"]
        customer_id = session.get("customer")
        subscription_id = session.get("subscription")
        if customer_id:
            result = await db.execute(select(User).where(User.stripe_customer_id == customer_id))
            user = result.scalar_one_or_none()
            if user:
                sub = stripe.Subscription.retrieve(subscription_id)
                price_id = sub["items"]["data"][0]["price"]["id"]
                if price_id == settings.STRIPE_PRICE_PRO:
                    user.plan = PlanTier.PRO.value
                else:
                    user.plan = PlanTier.STARTER.value
                user.stripe_subscription_id = subscription_id
                await db.commit()
    elif event["type"] == "customer.subscription.deleted":
        sub = event["data"]["object"]
        customer_id = sub.get("customer")
        if customer_id:
            result = await db.execute(select(User).where(User.stripe_customer_id == customer_id))
            user = result.scalar_one_or_none()
            if user:
                user.plan = PlanTier.FREE.value
                user.stripe_subscription_id = None
                await db.commit()
    return JSONResponse({"status": "ok"})
