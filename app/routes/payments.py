from flask import Blueprint, render_template, redirect, url_for, flash, request, current_app
from app import db
from app.models import Appointment, OpenSlot
import stripe

bp = Blueprint("payments", __name__, url_prefix="/pay")


@bp.get("/deposit/<int:appointment_id>")
def pay_deposit(appointment_id):
    appt = Appointment.query.get_or_404(appointment_id)

    # pending以外なら確認へ
    if appt.deposit_status != "pending":
        return redirect(url_for("public.booking_confirm", appointment_id=appt.id))

    sk = current_app.config.get("STRIPE_SECRET_KEY", "")
    pk = current_app.config.get("STRIPE_PUBLISHABLE_KEY", "")

    if not sk or not pk:
        flash("Stripeキーが未設定です（Elements決済を使うには設定が必要）", "warning")
        return render_template("pay_deposit.html", appt=appt, publishable_key="", client_secret="")

    stripe.api_key = sk

    # すでにPIがあるなら再利用（連打対策）
    if appt.payment_intent_id:
        intent = stripe.PaymentIntent.retrieve(appt.payment_intent_id)
        client_secret = intent["client_secret"]
    else:
        intent = stripe.PaymentIntent.create(
            amount=appt.deposit_amount,
            currency="jpy",
            automatic_payment_methods={"enabled": True},
            metadata={"appointment_id": str(appt.id)},
        )
        appt.payment_intent_id = intent["id"]
        db.session.commit()
        client_secret = intent["client_secret"]

    return render_template(
        "pay_deposit.html",
        appt=appt,
        publishable_key=pk,
        client_secret=client_secret,
    )


@bp.get("/success/<int:appointment_id>")
def pay_success(appointment_id):
    """
    クライアント側で決済成功した後に飛ばす。
    Webhookが動けば自動反映されるけど、デモ用にここでも確定させる。
    """
    appt = Appointment.query.get_or_404(appointment_id)

    sk = current_app.config.get("STRIPE_SECRET_KEY", "")
    if not sk or not appt.payment_intent_id:
        return redirect(url_for("public.booking_confirm", appointment_id=appt.id))

    stripe.api_key = sk
    pi = stripe.PaymentIntent.retrieve(appt.payment_intent_id)

    if pi["status"] == "succeeded" and appt.deposit_status == "pending":
        appt.deposit_status = "paid"
        appt.status = "booked"
        slot = OpenSlot.query.get(appt.slot_id)
        if slot:
            slot.status = "filled"
        db.session.commit()

    return redirect(url_for("public.booking_confirm", appointment_id=appt.id))


@bp.post("/webhook")
def stripe_webhook():
    secret = current_app.config.get("STRIPE_WEBHOOK_SECRET", "")
    payload = request.data
    sig = request.headers.get("Stripe-Signature", "")

    sk = current_app.config.get("STRIPE_SECRET_KEY", "")
    stripe.api_key = sk

    try:
        if secret:
            event = stripe.Webhook.construct_event(payload, sig, secret)
        else:
            event = stripe.Event.construct_from(request.get_json(), stripe.api_key)
    except Exception:
        return ("bad signature", 400)

    if event["type"] == "payment_intent.succeeded":
        pi = event["data"]["object"]
        appt_id = int(pi["metadata"].get("appointment_id"))
        from app.models import Appointment, OpenSlot  # 循環import回避

        appt = Appointment.query.get(appt_id)
        if appt and appt.deposit_status == "pending":
            appt.deposit_status = "paid"
            appt.status = "booked"
            slot = OpenSlot.query.get(appt.slot_id)
            if slot:
                slot.status = "filled"
            db.session.commit()

    return ("ok", 200)