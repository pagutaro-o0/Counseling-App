import secrets
import json
from datetime import datetime

from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app
from flask_login import login_required, current_user

from app import db
from app.models import Client, OpenSlot, DepositSetting, Appointment
from app.mailer import send_bulk_email, is_email

bp = Blueprint("admin", __name__, url_prefix="/admin")
def compute_refund_rate(refund_rule_json: str, hours_before: float) -> int:
    """
    refund_rule_json 例:
    [
      {"before_hours":24,"refund_rate":100},
      {"before_hours":0,"refund_rate":0}
    ]
    hours_before が 30 -> 100%
    hours_before が 10 -> 0%
    """
    try:
        rules = json.loads(refund_rule_json or "[]")
    except Exception:
        rules = []

    # before_hours の大きい順で判定（条件に合った最初のやつ）
    rules = sorted(rules, key=lambda x: x.get("before_hours", 0), reverse=True)

    for r in rules:
        bh = float(r.get("before_hours", 0))
        rr = int(r.get("refund_rate", 0))
        if hours_before >= bh:
            return max(0, min(100, rr))

    return 0

@bp.route("/clients", methods=["GET", "POST"])
@login_required
def clients():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        contact = request.form.get("contact", "").strip()
        accepts_urgent = True if request.form.get("accepts_urgent") == "on" else False

        if not name:
            flash("名前を入力してください", "warning")
            return redirect(url_for("admin.clients"))

        c = Client(
            user_id=current_user.id,
            name=name,
            contact=contact,
            accepts_urgent=accepts_urgent,
        )
        db.session.add(c)
        db.session.commit()
                # --- ここから通知メール送信（MVP） ---
        clients = (
            Client.query.filter_by(user_id=current_user.id, accepts_urgent=True)
            .order_by(Client.created_at.desc())
            .all()
        )

        to_list = []
        for c in clients:
            if c.contact and is_email(c.contact):
                to_list.append(c.contact.strip())

        

        subject = "【空き枠が出ました】予約受付"
        html = f"""
        <p>空き枠が出ました。先着で確定します。</p>
        <p><a href="{public_url}">こちらから予約</a></p>
        <p>日時: {start_at} - {end_at}</p>
        """

        if to_list:
            sent, err = send_bulk_email(
                current_app.config.get("SENDGRID_API_KEY", ""),
                current_app.config.get("MAIL_FROM", ""),
                to_list,
                subject,
                html
            )
            if sent > 0:
                flash(f"通知メールを送信しました: {sent}件", "info")
            elif err:
                flash(f"メール送信失敗: {err}", "warning")
        else:
            flash("通知ONの顧客にメールアドレスが登録されていません", "warning")
        # --- ここまで ---
        flash("顧客を追加しました", "success")
        return redirect(url_for("admin.clients"))

    clients = (
        Client.query.filter_by(user_id=current_user.id)
        .order_by(Client.created_at.desc())
        .all()
    )
    return render_template("admin_clients.html", clients=clients)


@bp.post("/clients/<int:client_id>/toggle")
@login_required
def toggle_client(client_id):
    c = Client.query.filter_by(id=client_id, user_id=current_user.id).first_or_404()
    c.accepts_urgent = not c.accepts_urgent
    db.session.commit()
    return redirect(url_for("admin.clients"))

@bp.route("/slots", methods=["GET", "POST"])
@login_required
def slots():
    if request.method == "POST":
        start_str = request.form.get("start_at")
        end_str = request.form.get("end_at")
        mode = request.form.get("mode", "online")

        try:
            start_at = datetime.fromisoformat(start_str)
            end_at = datetime.fromisoformat(end_str)
        except Exception:
            flash("日時形式が不正です（例: 2026-02-16 15:00）", "danger")
            return redirect(url_for("admin.slots"))

        if end_at <= start_at:
            flash("終了は開始より後にしてください", "warning")
            return redirect(url_for("admin.slots"))

        token = secrets.token_urlsafe(24)
        slot = OpenSlot(
            user_id=current_user.id,
            start_at=start_at,
            end_at=end_at,
            mode=mode,
            token=token,
            status="open",
        )
        db.session.add(slot)
        db.session.commit()

        # --- 通知メール送信（空き枠作成時） ---
        clients = (
            Client.query.filter_by(user_id=current_user.id, accepts_urgent=True)
            .order_by(Client.created_at.desc())
            .all()
        )

        to_list = []
        for c in clients:
            if c.contact and is_email(c.contact):
                to_list.append(c.contact.strip())

        public_url = url_for("public.slot_page", token=token, _external=True)

        subject = "【空き枠が出ました】予約受付"
        html = f"""
        <p>空き枠が出ました。先着で確定します。</p>
        <p><a href="{public_url}">こちらから予約</a></p>
        <p>日時: {start_at} - {end_at}</p>
        """

        if to_list:
            sent, err = send_bulk_email(
                current_app.config.get("SENDGRID_API_KEY", ""),
                current_app.config.get("MAIL_FROM", ""),
                to_list,
                subject,
                html,
            )
            if sent > 0:
                flash(f"通知メールを送信しました: {sent}件", "info")
            elif err:
                flash(f"メール送信失敗: {err}", "warning")
        else:
            flash("通知ONの顧客にメールアドレスが登録されていません", "warning")
        # --- ここまで ---

        flash(f"空き枠を作成しました。共有URL: /s/{token}", "success")
        return redirect(url_for("admin.slots"))

    # GET のときはここに来る（←ここがPOSTブロックの外側になってるのが超重要）
    slots = (
        OpenSlot.query.filter_by(user_id=current_user.id)
        .order_by(OpenSlot.start_at.desc())
        .all()
    )
    return render_template("admin_slots.html", slots=slots)


@bp.route("/deposit", methods=["GET", "POST"])
@login_required
def deposit():
    setting = DepositSetting.query.filter_by(user_id=current_user.id).first()

    if request.method == "POST":
        setting.enabled = True if request.form.get("enabled") == "on" else False
        try:
            setting.amount = int(request.form.get("amount", "3000"))
        except ValueError:
            setting.amount = 3000

        if setting.amount < 0:
            setting.amount = 0

        db.session.commit()
        flash("デポジット設定を保存しました", "success")
        return redirect(url_for("admin.deposit"))

    return render_template("admin_deposit.html", setting=setting)


@bp.get("/appointments")
@login_required
def appointments():
    """
    予約一覧
    - ?status=all|booked|tentative|cancelled
    - ?nominated=all|yes|no
    """
    status = request.args.get("status", "all")
    nominated = request.args.get("nominated", "all")

    q = (
        Appointment.query
        .filter_by(user_id=current_user.id)
        .join(OpenSlot)
        .order_by(OpenSlot.start_at.desc())
    )

    if status != "all":
        q = q.filter(Appointment.status == status)

    if nominated == "yes":
        q = q.filter(Appointment.is_nominated.is_(True))
    elif nominated == "no":
        q = q.filter(Appointment.is_nominated.is_(False))

    appts = q.all()
    return render_template(
        "admin_appointments.html",
        appts=appts,
        status=status,
        nominated=nominated,
    )
@bp.post("/appointments/<int:appointment_id>/cancel")
@login_required
def cancel_appointment(appointment_id):
    appt = Appointment.query.filter_by(id=appointment_id, user_id=current_user.id).first_or_404()
    slot = OpenSlot.query.get(appt.slot_id)

    # すでにキャンセル済み
    if appt.status == "cancelled":
        flash("すでにキャンセル済みです", "warning")
        return redirect(url_for("admin.appointments"))

    # 開始までの残り時間
    hours_before = 0.0
    if slot and slot.start_at:
        delta = (slot.start_at - datetime.utcnow()).total_seconds()
        hours_before = delta / 3600.0

    # 予約キャンセル、枠は再オープン
    appt.status = "cancelled"
    if slot:
        slot.status = "open"

    # デポジット返金ルール
    if appt.deposit_amount > 0 and appt.deposit_status == "paid":
        setting = DepositSetting.query.filter_by(user_id=current_user.id).first()
        refund_rate = 0
        if setting:
            refund_rate = compute_refund_rate(setting.refund_rule_json, hours_before)

        refund_amount = int(appt.deposit_amount * refund_rate / 100)
        fee_amount = appt.deposit_amount - refund_amount

        if refund_amount > 0:
            appt.deposit_status = "refunded"
            flash(f"キャンセル：返金 {refund_rate}%（¥{refund_amount}）/ キャンセル料 ¥{fee_amount}", "info")
        else:
            appt.deposit_status = "forfeited"
            flash(f"キャンセル：返金なし（キャンセル料 ¥{fee_amount}）", "info")

    elif appt.deposit_status == "pending":
        appt.deposit_status = "none"
        flash("キャンセルしました（支払い前のため返金処理なし）", "info")
    else:
        flash("キャンセルしました", "info")

    db.session.commit()
    return redirect(url_for("admin.appointments"))