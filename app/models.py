from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin
from app import db, login_manager


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    clients = db.relationship("Client", backref="user", lazy=True, cascade="all, delete-orphan")
    open_slots = db.relationship("OpenSlot", backref="user", lazy=True, cascade="all, delete-orphan")
    deposit_setting = db.relationship(
        "DepositSetting", backref="user", uselist=False, lazy=True, cascade="all, delete-orphan"
    )

    def set_password(self, password: str):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


class Client(db.Model):
    __tablename__ = "clients"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)

    name = db.Column(db.String(120), nullable=False)
    contact = db.Column(db.String(255), nullable=True)  # email or LINE id
    accepts_urgent = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class OpenSlot(db.Model):
    __tablename__ = "open_slots"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)

    start_at = db.Column(db.DateTime, nullable=False)
    end_at = db.Column(db.DateTime, nullable=False)
    mode = db.Column(db.String(20), default="online")  # online / onsite
    status = db.Column(db.String(20), default="open")  # open / filled / expired
    token = db.Column(db.String(64), unique=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    appointment = db.relationship("Appointment", backref="slot", uselist=False, lazy=True)


class Appointment(db.Model):
    __tablename__ = "appointments"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    client_id = db.Column(db.Integer, db.ForeignKey("clients.id"), nullable=False)
    slot_id = db.Column(db.Integer, db.ForeignKey("open_slots.id"), nullable=False)

    is_nominated = db.Column(db.Boolean, default=False)

    deposit_amount = db.Column(db.Integer, default=0)
    deposit_status = db.Column(db.String(20), default="none")  # none/pending/paid/refunded/forfeited
    payment_intent_id = db.Column(db.String(255), nullable=True)

    status = db.Column(db.String(20), default="tentative")  # tentative/booked/cancelled
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    client = db.relationship("Client", backref="appointments", lazy=True)


class DepositSetting(db.Model):
    __tablename__ = "deposit_settings"

    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), primary_key=True)
    enabled = db.Column(db.Boolean, default=False)
    amount = db.Column(db.Integer, default=3000)

    # simple JSON rules (future use)
    # e.g. [{"before_hours":24,"refund_rate":100},{"before_hours":0,"refund_rate":0}]
    refund_rule_json = db.Column(
        db.Text,
        default='[{"before_hours":24,"refund_rate":100},{"before_hours":0,"refund_rate":0}]'
    )