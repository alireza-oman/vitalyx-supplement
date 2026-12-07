import os
import uuid
from pathlib import Path

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    send_from_directory,
    url_for,
)
from flask_login import current_user, login_required
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.utils import secure_filename

from app.extensions import db, limiter
from app.forms import PaymentForm
from app.models import Order, Payment

payment_bp = Blueprint("payments", __name__, url_prefix="/payments")


def _generate_receipt_filename(file_data):
    original_name = secure_filename(file_data.filename or "")
    extension = os.path.splitext(original_name)[1].lower()
    if extension not in {".jpg", ".jpeg", ".png", ".webp"}:
        extension = ".jpg"
    return f"{uuid.uuid4().hex}{extension}"


@payment_bp.route("/submit-payment/<int:order_id>", methods=["GET", "POST"])
@login_required
@limiter.limit("10 per minute")
def submit_payment(order_id):
    form = PaymentForm()

    user_order = Order.query.filter_by(
        id=order_id,
        user_id=current_user.id,
    ).first()

    if not user_order:
        flash("Order does not exist.", "danger")
        return redirect(url_for("orders.my_orders"))

    if user_order.status != "awaiting_payment" or user_order.payment_status == "paid":
        flash("This order is not awaiting payment.", "warning")
        return redirect(url_for("orders.order_detail", order_id=order_id))

    pending_payment = Payment.query.filter_by(
        order_id=user_order.id,
        status="pending",
    ).first()

    if pending_payment:
        flash("Your payment receipt is already waiting for review.", "warning")
        return redirect(url_for("orders.order_detail", order_id=order_id))

    if form.validate_on_submit():
        tracking_number = form.tracking_number.data.strip()

        duplicate_tracking = Payment.query.filter(
            Payment.tracking_number == tracking_number,
            Payment.status != "rejected",
        ).first()

        if duplicate_tracking:
            flash("This transaction reference number has already been submitted.", "danger")
            return render_template(
                "payments/submit_payment.html",
                form=form,
                order=user_order,
            )

        image = form.receipt_image.data
        filename = _generate_receipt_filename(image)

        upload_folder = Path(current_app.instance_path) / "receipts"
        upload_folder.mkdir(parents=True, exist_ok=True)

        image_path = upload_folder / filename

        try:
            image.save(image_path)
        except OSError:
            current_app.logger.exception("Receipt image save failed.")
            flash("Could not save the receipt image. Please try again.", "danger")
            return redirect(url_for("orders.order_detail", order_id=order_id))

        payment = Payment(
            order_id=user_order.id,
            amount=user_order.total_amount,
            method="card_transfer",
            tracking_number=tracking_number,
            receipt_image=filename,
            status="pending",
        )

        try:
            user_order.status = "pending_review"
            user_order.payment_status = "pending_review"
            db.session.add(payment)
            db.session.commit()
            flash("Payment receipt submitted successfully and is now under review.", "success")
        except SQLAlchemyError:
            db.session.rollback()
            image_path.unlink(missing_ok=True)
            current_app.logger.exception("Payment submission failed.")
            flash("Could not submit payment. Please try again.", "danger")

        return redirect(url_for("orders.order_detail", order_id=order_id))

    return render_template(
        "payments/submit_payment.html",
        form=form,
        order=user_order,
    )


@payment_bp.route("/receipts/<path:filename>")
@login_required
def view_receipt(filename):
    safe_filename = os.path.basename(filename)
    payment = Payment.query.filter_by(receipt_image=safe_filename).first_or_404()

    if not current_user.is_admin and payment.order.user_id != current_user.id:
        abort(403)

    upload_folder = Path(current_app.instance_path) / "receipts"
    return send_from_directory(upload_folder, safe_filename)