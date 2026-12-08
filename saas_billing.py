"""
HookLab SaaS - Payment & Subscription Engine (Razorpay + Stripe + Local Sandbox)
Supports:
- Razorpay Orders (INR / UPI / Cards) + HMAC-SHA256 signature verification
- Stripe Checkout Sessions (USD Global) + Stripe-Signature webhook verification
- Safe Local Sandbox mode when live keys are not configured yet
"""

import hmac
import hashlib
import json
import os
import urllib.request
import urllib.parse
import base64

import config_loader
import saas_db


def _env(key: str, default: str = "") -> str:
    config_loader.load_dotenv_once()
    return os.environ.get(key, default).strip()


def get_billing_capabilities() -> dict:
    return {
        "razorpay_enabled": bool(_env("RAZORPAY_KEY_ID") and _env("RAZORPAY_KEY_SECRET")),
        "stripe_enabled": bool(_env("STRIPE_SECRET_KEY")),
        "razorpay_key_id": _env("RAZORPAY_KEY_ID"),
    }


def create_checkout(user: dict, plan_id: str, provider: str = "razorpay", currency: str = "INR", base_url: str = "http://localhost:5050") -> dict:
    if plan_id not in saas_db.PLANS or plan_id == "free":
        raise ValueError("Please select a paid plan (creator or pro).")

    plan = saas_db.PLANS[plan_id]
    provider = (provider or "razorpay").lower()
    currency = (currency or "INR").upper()

    if provider == "razorpay":
        key_id = _env("RAZORPAY_KEY_ID")
        key_secret = _env("RAZORPAY_KEY_SECRET")
        if key_id and key_secret:
            amount_paise = plan["price_inr"] * 100
            payload = json.dumps({
                "amount": amount_paise,
                "currency": "INR",
                "receipt": f"hooklab_u{user['id']}_{plan_id}",
                "notes": {"user_id": str(user["id"]), "plan_id": plan_id},
            }).encode("utf-8")
            auth_b64 = base64.b64encode(f"{key_id}:{key_secret}".encode("utf-8")).decode("utf-8")
            req = urllib.request.Request(
                "https://api.razorpay.com/v1/orders",
                data=payload,
                headers={"Authorization": f"Basic {auth_b64}", "Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                order = json.loads(resp.read().decode("utf-8"))
            saas_db.create_billing_order(
                order_id=order["id"],
                user_id=user["id"],
                plan_id=plan_id,
                provider="razorpay",
                amount_cents=amount_paise,
                currency="INR",
            )
            return {
                "mode": "razorpay",
                "key_id": key_id,
                "order_id": order["id"],
                "amount": order["amount"],
                "currency": order["currency"],
                "plan_id": plan_id,
                "plan_name": plan["name"],
            }

    if provider == "stripe":
        stripe_key = _env("STRIPE_SECRET_KEY")
        if stripe_key:
            amount_cents = plan["price_usd"] * 100
            form_data = urllib.parse.urlencode({
                "mode": "subscription",
                "success_url": f"{base_url}/pricing?success=1&plan={plan_id}",
                "cancel_url": f"{base_url}/pricing?canceled=1",
                "client_reference_id": str(user["id"]),
                "metadata[user_id]": str(user["id"]),
                "metadata[plan_id]": plan_id,
                "line_items[0][price_data][currency]": "usd",
                "line_items[0][price_data][unit_amount]": str(amount_cents),
                "line_items[0][price_data][recurring][interval]": "month",
                "line_items[0][price_data][product_data][name]": f"HookLab {plan['name']} Plan",
                "line_items[0][quantity]": "1",
            }).encode("utf-8")
            req = urllib.request.Request(
                "https://api.stripe.com/v1/checkout/sessions",
                data=form_data,
                headers={"Authorization": f"Bearer {stripe_key}"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                session_obj = json.loads(resp.read().decode("utf-8"))
            return {
                "mode": "stripe",
                "checkout_url": session_obj["url"],
                "session_id": session_obj["id"],
                "plan_id": plan_id,
            }

    caps = get_billing_capabilities()
    if provider == "razorpay" and not caps["razorpay_enabled"]:
        if caps["stripe_enabled"]:
            raise ValueError("Razorpay is not configured. Please pay with Stripe.")
    elif provider == "stripe" and not caps["stripe_enabled"]:
        if caps["razorpay_enabled"]:
            raise ValueError("Stripe is not configured. Please pay with Razorpay.")
    elif provider not in ("razorpay", "stripe"):
        if caps["razorpay_enabled"] or caps["stripe_enabled"]:
            raise ValueError("Sandbox checkout is disabled when live payments are active.")

    if _env("HOOKLAB_ALLOW_SANDBOX", "1") == "0":
        raise ValueError("Billing provider is not configured for this plan.")

    # Sandbox fallback only when neither live payment provider is configured
    updated_user = saas_db.upgrade_user_plan(
        user_id=user["id"],
        plan_id=plan_id,
        provider="sandbox",
        provider_sub_id=f"sandbox_{user['id']}_{plan_id}",
        currency=currency,
    )
    return {
        "mode": "sandbox",
        "upgraded": True,
        "user": updated_user,
        "message": f"Sandbox upgrade complete! Switched to {plan['name']} ({plan['minutes_quota']} mins/mo).",
    }


def verify_razorpay_payment(user_id: int, plan_id: str, order_id: str, payment_id: str, signature: str) -> dict:
    key_secret = _env("RAZORPAY_KEY_SECRET")
    if not key_secret:
        raise ValueError("RAZORPAY_KEY_SECRET is not configured.")
    if not order_id or not payment_id:
        raise ValueError("Missing Razorpay order_id or payment_id.")
    body = f"{order_id}|{payment_id}".encode("utf-8")
    expected = hmac.new(key_secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature or ""):
        raise ValueError("Invalid Razorpay payment signature.")
    order = saas_db.claim_billing_order(order_id=order_id, user_id=user_id, payment_id=payment_id)
    authoritative_plan_id = order["plan_id"]
    return saas_db.upgrade_user_plan(
        user_id=user_id,
        plan_id=authoritative_plan_id,
        provider="razorpay",
        provider_sub_id=payment_id,
        currency=order.get("currency", "INR"),
    )


def verify_stripe_webhook(payload_bytes: bytes, sig_header: str) -> dict:
    webhook_secret = _env("STRIPE_WEBHOOK_SECRET")
    if not webhook_secret:
        raise ValueError("STRIPE_WEBHOOK_SECRET is not configured.")

    parts = {}
    for item in (sig_header or "").split(","):
        if "=" in item:
            k, v = item.split("=", 1)
            parts[k.strip()] = v.strip()

    timestamp = parts.get("t", "")
    v1_sig = parts.get("v1", "")
    if not timestamp or not v1_sig:
        raise ValueError("Missing Stripe signature header fields.")

    signed_payload = f"{timestamp}.{payload_bytes.decode('utf-8')}".encode("utf-8")
    expected = hmac.new(webhook_secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, v1_sig):
        raise ValueError("Invalid Stripe webhook signature.")

    event = json.loads(payload_bytes.decode("utf-8"))
    if event.get("type") == "checkout.session.completed":
        obj = event.get("data", {}).get("object", {})
        if obj.get("payment_status") not in (None, "paid", "no_payment_required"):
            return {"received": True, "event_type": event.get("type"), "skipped": "unpaid"}
        if not saas_db.mark_webhook_processed(event.get("id", ""), "stripe"):
            return {"received": True, "event_type": event.get("type"), "duplicate": True}
        meta = obj.get("metadata", {})
        user_id = int(meta.get("user_id") or obj.get("client_reference_id") or 0)
        plan_id = meta.get("plan_id", "creator")
        if user_id and plan_id in saas_db.PLANS:
            saas_db.upgrade_user_plan(
                user_id=user_id,
                plan_id=plan_id,
                provider="stripe",
                provider_sub_id=obj.get("subscription") or obj.get("id", ""),
                currency="USD",
            )
    return {"received": True, "event_type": event.get("type")}
