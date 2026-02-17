from flask import Blueprint, render_template, request, redirect, url_for, flash
from app import db
from app.models import OpenSlot, Client, Appointment, DepositSetting

bp = Blueprint("public", __name__)


@bp.get("/s/<token>")
def slot_page(token):
    slot = OpenSlot.query.filter_by(token=token).first_or_404()

    if slot.status != "open":
        return render_template("slot_public.html", slot=slot, closed=True)

    clients = (
        Client.query.filter_by(user_id=slot.user_id, accepts_urgent=True)
        .order_by(Client.name.asc())
        .all()
    )
    setting = DepositSetting.query.filter_by(user_id=slot.user_id).first()
    return render_template(
        "slot_public.html",
        slot=slot,
        clients=clients,
        setting=setting,
        closed=False,
    )


@bp.post("/s/<token>/book")
def book_slot(token):
    slot = OpenSlot.query.filter_by(token=token).first_or_404()

    # 先着：openじゃなければ弾く
    if slot.status != "open":
        flash("この枠はすでに埋まりました", "warning")
        return redirect(url_for("public.slot_page", token=token))

    client_id = int(request.form.get("client_id"))
    is_nominated = True if request.form.get("is_nominated") == "on" else False

    # slot.user_id の顧客だけ許可（他人の顧客IDで予約されないように）
    client = Client.query.filter_by(id=client_id, user_id=slot.user_id).first_or_404()

    setting = DepositSetting.query.filter_by(user_id=slot.user_id).first()

    appt = Appointment(
        user_id=slot.user_id,
        client_id=client.id,
        slot_id=slot.id,
        is_nominated=is_nominated,
    )

    # 指名 かつ デポジットONなら支払いへ
    if is_nominated and setting and setting.enabled and setting.amount > 0:
        appt.deposit_amount = setting.amount
        appt.deposit_status = "pending"
        appt.status = "tentative"

        db.session.add(appt)
        db.session.commit()

        return redirect(url_for("payments.pay_deposit", appointment_id=appt.id))

    # 指名なし or デポジットなし → 即確定
    appt.deposit_amount = 0
    appt.deposit_status = "none"
    appt.status = "booked"

    slot.status = "filled"

    db.session.add(appt)
    db.session.commit()

    return redirect(url_for("public.booking_confirm", appointment_id=appt.id))


@bp.get("/confirm/<int:appointment_id>")
def booking_confirm(appointment_id):
    appt = Appointment.query.get_or_404(appointment_id)
    return render_template("booking_confirm.html", appt=appt)