from datetime import datetime, timezone

from sqlalchemy import CheckConstraint

from app.extensions import db


class Payment(db.Model):
    __tablename__ = "payments"

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_payment_amount_positive"),
    )

    id = db.Column(db.Integer, primary_key=True)

    order_id = db.Column(
        db.Integer,
        db.ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    amount = db.Column(db.Numeric(12, 2), nullable=False)
    method = db.Column(db.String(30), default="card_transfer", nullable=False)
    tracking_number = db.Column(db.String(100), nullable=False, index=True)
    receipt_image = db.Column(db.String(255), nullable=False)

    status = db.Column(
        db.String(20),
        default="pending",
        nullable=False,
        index=True,
    )

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    reviewed_at = db.Column(db.DateTime(timezone=True), nullable=True)

    order = db.relationship("Order", back_populates="payments")

    def __repr__(self):
        return f"<Payment #{self.id} for Order #{self.order_id} ({self.status})>"