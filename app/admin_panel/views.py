import datetime
import os
import uuid
from decimal import Decimal
from urllib.parse import urlparse

from flask import current_app, flash, redirect, request, url_for
from flask_admin import AdminIndexView, expose
from flask_admin.contrib.sqla import ModelView
from flask_admin.form.upload import ImageUploadField
from flask_login import current_user
from flask_wtf.csrf import generate_csrf
from markupsafe import Markup, escape
from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import joinedload
from werkzeug.utils import secure_filename
from wtforms import TextAreaField, ValidationError

from app.extensions import db
from app.models import Order, Payment, Product, User

PRODUCT_UPLOAD_PATH = os.path.abspath(
    os.path.join(
        os.path.dirname(__file__),
        "..",
        "static",
        "uploads",
        "products",
    )
)

os.makedirs(PRODUCT_UPLOAD_PATH, exist_ok=True)


def secure_image_name(obj, file_data):
    original_name = secure_filename(file_data.filename or "")
    extension = os.path.splitext(original_name)[1].lower()
    return f"{uuid.uuid4().hex}{extension}"


def _is_safe_referrer(target):
    if not target or "\\" in target:
        return False
    parsed = urlparse(target)
    return not parsed.netloc or parsed.netloc == request.host


class StrictAdminIndexView(AdminIndexView):
    def is_accessible(self):
        return (
            current_user.is_authenticated
            and getattr(current_user, "is_admin", False)
        )

    def inaccessible_callback(self, name, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for("auth.login", next=request.url))
        return redirect(url_for("main.home"))

    @expose("/")
    def index(self):
        total_revenue = (
            db.session.query(func.coalesce(func.sum(Order.total_amount), 0))
            .filter(
                Order.payment_status == "paid",
                Order.status != "rejected",
            )
            .scalar()
        ) or Decimal("0.00")

        total_orders = Order.query.count()
        pending_orders = Order.query.filter(
            Order.status.in_(["awaiting_payment", "pending_review", "pending"])
        ).count()

        pending_payments_count = Payment.query.filter_by(status="pending").count()
        total_products = Product.query.count()
        total_users = User.query.count()

        recent_orders = (
            Order.query.options(joinedload(Order.user))
            .order_by(Order.created_at.desc())
            .limit(6)
            .all()
        )
        pending_payments = (
            Payment.query.options(joinedload(Payment.order))
            .filter_by(status="pending")
            .order_by(Payment.created_at.desc())
            .limit(5)
            .all()
        )
        low_stock_products = (
            Product.query.filter(Product.stock <= 5)
            .order_by(Product.stock.asc())
            .limit(5)
            .all()
        )

        return self.render(
            "admin/dashboard.html",
            total_revenue=total_revenue,
            total_orders=total_orders,
            pending_orders=pending_orders,
            pending_payments_count=pending_payments_count,
            total_products=total_products,
            total_users=total_users,
            recent_orders=recent_orders,
            pending_payments=pending_payments,
            low_stock_products=low_stock_products,
        )


class SecureModelView(ModelView):
    page_size = 20

    def is_accessible(self):
        return (
            current_user.is_authenticated
            and getattr(current_user, "is_admin", False)
        )

    def inaccessible_callback(self, name, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for("auth.login", next=request.url))
        return redirect(url_for("main.home"))


class UserAdminView(SecureModelView):
    can_create = False
    can_view_details = True

    column_list = ["id", "username", "email", "is_admin", "created_at"]
    column_searchable_list = ["username", "email"]
    column_filters = ["is_admin", "created_at"]
    column_editable_list = ["is_admin"]
    column_exclude_list = ["password_hash"]
    column_details_list = ["id", "username", "email", "is_admin", "created_at"]
    form_columns = ["username", "email", "is_admin"]
    column_default_sort = ("created_at", True)

    def on_model_change(self, form, model, is_created):
        if not is_created and model.id == current_user.id and not model.is_admin:
            raise ValidationError("You cannot remove admin privileges from your own account.")

    def on_model_delete(self, model):
        if model.id == current_user.id:
            raise ValidationError("You cannot delete your own admin account.")


class CategoryAdminView(SecureModelView):
    column_list = ["name", "slug", "is_active", "created_at"]
    column_editable_list = ["name", "is_active"]
    column_searchable_list = ["name", "slug"]
    column_filters = ["is_active"]
    column_default_sort = ("created_at", True)

    form_columns = ["name", "slug", "description", "is_active"]
    form_overrides = {"description": TextAreaField}


def format_product_image(view, context, product, name):
    if product.image and product.image.startswith(("http://", "https://")):
        image_url = product.image
    elif product.image:
        filename = os.path.basename(product.image)
        image_url = url_for(
            "static",
            filename=f"uploads/products/{filename}",
        )
    else:
        image_url = url_for(
            "static",
            filename="images/products/default-product.png",
        )

    return Markup(
        '<img src="{}" alt="Product" '
        'style="width:44px;height:44px;object-fit:cover;border-radius:7px;">'
    ).format(escape(image_url))


class ProductAdminView(SecureModelView):
    column_list = [
        "image",
        "name",
        "brand",
        "category",
        "price",
        "stock",
        "is_active",
    ]

    column_formatters = {
        "image": format_product_image,
    }

    column_editable_list = ["price", "stock", "is_active"]
    column_searchable_list = ["name", "slug", "brand"]
    column_filters = ["is_active", "brand", "price", "stock", "category"]
    column_sortable_list = ["name", "brand", "price", "stock", "is_active", "created_at"]

    form_columns = [
        "name",
        "slug",
        "brand",
        "category",
        "price",
        "stock",
        "image",
        "description",
        "is_active",
    ]

    form_overrides = {
        "description": TextAreaField,
        "image": ImageUploadField,
    }

    form_args = {
        "image": {
            "label": "Product Image",
            "base_path": PRODUCT_UPLOAD_PATH,
            "url_relative_path": "uploads/products/",
            "allowed_extensions": ["jpg", "jpeg", "png", "webp"],
            "namegen": secure_image_name,
        }
    }

    form_widget_args = {
        "description": {"rows": 4},
        "slug": {"placeholder": "e.g. vitalyx-iso-whey"},
    }

    column_default_sort = ("created_at", True)


def format_order_customer(view, context, order, name):
    if not order.user:
        return "Unknown Customer"

    return Markup("{} ({})").format(
        escape(order.user.username),
        escape(order.user.email),
    )


def format_order_items(view, context, order, name):
    if not order.items:
        return "No items found."

    rows = []

    for item in order.items:
        rows.append(
            Markup(
                """
                <div style="margin-bottom:12px;padding-bottom:10px;
                            border-bottom:1px solid var(--adm-border, #e8e8e8);">
                    <strong>{}</strong>
                    <div>Quantity: {}</div>
                    <div>Unit price: ${:,.2f}</div>
                    <div>Line total: ${:,.2f}</div>
                </div>
                """
            ).format(
                escape(item.product_name),
                item.quantity,
                item.unit_price,
                item.line_total,
            )
        )

    return Markup("").join(rows)


def format_order_payments(view, context, order, name):
    if not order.payments:
        return "No payment receipts submitted yet."

    csrf_token = generate_csrf()
    rows = []

    for pay in sorted(order.payments, key=lambda p: p.created_at, reverse=True):
        receipt_url = get_payment_receipt_url(pay)
        payment_detail_url = url_for("payment.details_view", id=pay.id)
        status = (pay.status or "pending").lower()

        receipt_link = (
            Markup(
                '<a href="{}" target="_blank" rel="noopener noreferrer" style="margin-right:12px;">View Receipt</a>'
            ).format(escape(receipt_url))
            if receipt_url
            else ""
        )

        action_forms = Markup("")
        if status == "pending":
            approve_url = url_for("payment.approve_payment", payment_id=pay.id)
            reject_url = url_for("payment.reject_payment", payment_id=pay.id)
            action_forms = Markup(
                """
                <div style="display:flex;gap:8px;margin-top:8px;flex-wrap:wrap;">
                    <form method="POST" action="{}" data-confirm="Approve this payment receipt?">
                        <input type="hidden" name="csrf_token" value="{}">
                        <button type="submit" class="btn btn-success btn-xs">Approve Payment</button>
                    </form>
                    <form method="POST" action="{}" data-confirm="Reject this payment receipt?">
                        <input type="hidden" name="csrf_token" value="{}">
                        <button type="submit" class="btn btn-danger btn-xs">Reject Payment</button>
                    </form>
                </div>
                """
            ).format(approve_url, csrf_token, reject_url, csrf_token)

        rows.append(
            Markup(
                """
                <div style="margin-bottom:12px;padding:12px;border-radius:8px;
                            border:1px solid var(--adm-border, #e8e8e8);
                            background:var(--adm-surface-alt, #f8f9fa);">
                    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
                        <strong>Ref: {}</strong>
                        <span class="payment-status payment-status--{}">{}</span>
                    </div>
                    <div style="margin-top:4px;font-size:12.5px;">Amount: ${:,.2f}</div>
                    <div style="margin-top:6px;font-size:12.5px;">
                        {}
                        <a href="{}">Payment #{} Details</a>
                    </div>
                    {}
                </div>
                """
            ).format(
                escape(pay.tracking_number),
                escape(status),
                escape(status.title()),
                pay.amount,
                receipt_link,
                escape(payment_detail_url),
                pay.id,
                action_forms,
            )
        )

    return Markup("").join(rows)


class OrderAdminView(SecureModelView):
    details_template = "admin/orders/details.html"

    can_create = False
    can_edit = False
    can_delete = False
    can_view_details = True

    column_list = [
        "order_number",
        "user",
        "status",
        "payment_status",
        "total_amount",
        "created_at",
    ]

    column_labels = {
        "order_number": "Order Number",
        "user": "Customer",
        "status": "Order Status",
        "payment_status": "Payment Status",
        "total_amount": "Total Amount",
        "created_at": "Created At",
        "payments": "Submitted Payments",
    }

    column_formatters = {
        "user": format_order_customer,
    }

    column_searchable_list = [
        "order_number",
        "status",
        "payment_status",
    ]

    column_filters = [
        "status",
        "payment_status",
        "created_at",
    ]

    column_sortable_list = [
        "order_number",
        "status",
        "payment_status",
        "total_amount",
        "created_at",
    ]

    column_details_list = [
        "id",
        "user",
        "order_number",
        "status",
        "payment_status",
        "subtotal",
        "shipping_cost",
        "discount_amount",
        "total_amount",
        "recipient_name",
        "phone",
        "shipping_address",
        "postal_code",
        "created_at",
        "updated_at",
        "items",
        "payments",
    ]

    column_formatters_detail = {
        "user": format_order_customer,
        "items": format_order_items,
        "payments": format_order_payments,
    }

    column_default_sort = ("created_at", True)

    def _get_order(self, order_id):
        return (
            Order.query
            .filter_by(id=order_id)
            .with_for_update()
            .populate_existing()
            .first()
        )

    def _order_details_url(self, order_id):
        return self.get_url(".details_view", id=order_id)

    def _show_order_not_found(self):
        flash("Order not found.", "danger")
        return redirect(self.get_url(".index_view"))

    def _show_database_error(self, message, order_id):
        db.session.rollback()
        current_app.logger.exception(
            "Order admin action failed for order %s.",
            order_id,
        )
        flash(message, "danger")
        return redirect(self._order_details_url(order_id))

    @expose("/approve/<int:order_id>/", methods=("POST",))
    def approve_order(self, order_id):
        if not self.is_accessible():
            return self.inaccessible_callback("approve_order")

        order = self._get_order(order_id)

        if order is None:
            return self._show_order_not_found()

        if order.status not in {"pending_review", "pending"}:
            flash("This order is not waiting for review.", "warning")
            return redirect(self._order_details_url(order_id))

        if order.payment_status == "paid":
            flash("This order has already been paid.", "warning")
            return redirect(self._order_details_url(order_id))

        try:
            order.status = "awaiting_payment"
            db.session.commit()
            flash("Order moved to awaiting payment.", "success")
        except SQLAlchemyError:
            return self._show_database_error(
                "Could not approve this order. Please try again.",
                order_id,
            )

        return redirect(self._order_details_url(order_id))

    @expose("/reject/<int:order_id>/", methods=("POST",))
    def reject_order(self, order_id):
        if not self.is_accessible():
            return self.inaccessible_callback("reject_order")

        order = self._get_order(order_id)

        if order is None:
            return self._show_order_not_found()

        allowed_statuses = {
            "pending_review",
            "pending",
            "awaiting_payment",
        }

        if order.status not in allowed_statuses:
            flash("This order cannot be rejected in its current status.", "warning")
            return redirect(self._order_details_url(order_id))

        if order.payment_status == "paid":
            flash("A paid order cannot be rejected here.", "warning")
            return redirect(self._order_details_url(order_id))

        try:
            items = sorted(
                order.items,
                key=lambda item: item.product_id or 0,
            )

            for item in items:
                if item.product_id is None:
                    continue

                product = (
                    Product.query
                    .filter_by(id=item.product_id)
                    .with_for_update()
                    .populate_existing()
                    .first()
                )

                if product is not None:
                    product.stock += item.quantity

            for payment in order.payments:
                if payment.status == "pending":
                    payment.status = "rejected"
                    payment.reviewed_at = datetime.datetime.now(datetime.timezone.utc)

            order.status = "rejected"
            if order.payment_status == "pending_review":
                order.payment_status = "failed"

            db.session.commit()
            flash("Order rejected and product stock restored.", "success")
        except SQLAlchemyError:
            return self._show_database_error(
                "Could not reject this order. Please try again.",
                order_id,
            )

        return redirect(self._order_details_url(order_id))

    @expose("/revoke-approval/<int:order_id>/", methods=("POST",))
    def revoke_approval(self, order_id):
        if not self.is_accessible():
            return self.inaccessible_callback("revoke_approval")

        order = self._get_order(order_id)

        if order is None:
            return self._show_order_not_found()

        can_revoke = (
            order.status == "awaiting_payment"
            and order.payment_status in {"unpaid", "failed"}
        )

        if not can_revoke:
            flash("This order's status cannot be reverted.", "warning")
            return redirect(self._order_details_url(order_id))

        try:
            order.status = "pending_review"
            db.session.commit()
            flash("Order moved back to pending review.", "success")
        except SQLAlchemyError:
            return self._show_database_error(
                "Could not update the order status.",
                order_id,
            )

        return redirect(self._order_details_url(order_id))

    @expose("/ship/<int:order_id>/", methods=("POST",))
    def ship_order(self, order_id):
        if not self.is_accessible():
            return self.inaccessible_callback("ship_order")

        order = self._get_order(order_id)

        if order is None:
            return self._show_order_not_found()

        if order.status != "processing" or order.payment_status != "paid":
            flash("Only paid orders in 'processing' status can be shipped.", "warning")
            return redirect(self._order_details_url(order_id))

        try:
            order.status = "shipped"
            db.session.commit()
            flash("Order has been marked as shipped.", "success")
        except SQLAlchemyError:
            return self._show_database_error(
                "Could not mark order as shipped.",
                order_id,
            )

        return redirect(self._order_details_url(order_id))

    @expose("/deliver/<int:order_id>/", methods=("POST",))
    def deliver_order(self, order_id):
        if not self.is_accessible():
            return self.inaccessible_callback("deliver_order")

        order = self._get_order(order_id)

        if order is None:
            return self._show_order_not_found()

        if order.status != "shipped":
            flash("Only shipped orders can be marked as delivered.", "warning")
            return redirect(self._order_details_url(order_id))

        try:
            order.status = "delivered"
            db.session.commit()
            flash("Order has been marked as delivered.", "success")
        except SQLAlchemyError:
            return self._show_database_error(
                "Could not mark order as delivered.",
                order_id,
            )

        return redirect(self._order_details_url(order_id))


def format_payment_order(view, context, payment, name):
    if payment.order:
        order_url = url_for("order.details_view", id=payment.order.id)
        return Markup('<a href="{}" class="payment-order-number">{}</a>').format(
            escape(order_url),
            escape(payment.order.order_number),
        )

    return f"Order #{payment.order_id}"


def get_payment_receipt_url(payment):
    if not payment.receipt_image:
        return None

    image = str(payment.receipt_image).strip().replace("\\", "/")
    filename = os.path.basename(image)

    if not filename:
        return None

    return url_for("payments.view_receipt", filename=filename)


def format_payment_receipt(view, context, payment, name):
    image_url = get_payment_receipt_url(payment)

    if not image_url:
        return "No receipt"

    return Markup(
        """
        <a href="{}" target="_blank" rel="noopener noreferrer">
            <img src="{}" alt="Payment receipt"
                 style="width:58px;height:48px;object-fit:cover;
                        border-radius:7px;border:1px solid var(--adm-border, #e8e5ef);">
        </a>
        """
    ).format(
        escape(image_url),
        escape(image_url),
    )


def format_payment_receipt_detail(view, context, payment, name):
    image_url = get_payment_receipt_url(payment)

    if not image_url:
        return "No receipt uploaded."

    return Markup(
        """
        <a href="{}" target="_blank" rel="noopener noreferrer">
            <img src="{}" alt="Payment receipt"
                 style="display:block;width:100%;max-width:420px;
                        max-height:520px;object-fit:contain;
                        border:1px solid var(--adm-border, #e8e5ef);border-radius:10px;">
        </a>
        <p style="color:var(--adm-text-muted, #858398);font-size:12px;margin-top:8px;">
            Click the image to open the original file.
        </p>
        """
    ).format(
        escape(image_url),
        escape(image_url),
    )


def format_payment_status(view, context, payment, name):
    status = (payment.status or "unknown").lower()

    status_labels = {
        "pending": ("Pending Review", "pending"),
        "approved": ("Approved", "approved"),
        "rejected": ("Rejected", "rejected"),
    }

    label, css_class = status_labels.get(
        status,
        (status.replace("_", " ").title(), "unknown"),
    )

    approve_url = url_for(
        f"{view.endpoint}.approve_payment",
        payment_id=payment.id,
    )

    reject_url = url_for(
        f"{view.endpoint}.reject_payment",
        payment_id=payment.id,
    )

    csrf_token = generate_csrf()

    badge = Markup(
        '<span class="payment-status payment-status--{}">{}</span>'
    ).format(
        css_class,
        escape(label),
    )

    buttons = []

    if status != "approved":
        buttons.append(
            Markup(
                """
                <form method="POST" action="{}" data-confirm="Approve this payment receipt?">
                    <input type="hidden" name="csrf_token" value="{}">
                    <button type="submit" class="vx-pay-btn vx-pay-btn--approve">
                        Approve
                    </button>
                </form>
                """
            ).format(approve_url, csrf_token)
        )

    if status != "rejected":
        buttons.append(
            Markup(
                """
                <form method="POST" action="{}" data-confirm="Reject this payment receipt?">
                    <input type="hidden" name="csrf_token" value="{}">
                    <button type="submit" class="vx-pay-btn vx-pay-btn--reject">
                        Reject
                    </button>
                </form>
                """
            ).format(reject_url, csrf_token)
        )

    actions = Markup(
        '<div style="display:flex; gap:6px; margin-top:8px; flex-wrap:wrap;">{}</div>'
    ).format(Markup("").join(buttons))

    return badge + actions


class PaymentAdminView(SecureModelView):
    list_template = "admin/payments/list.html"
    details_template = "admin/payments/details.html"

    can_create = False
    can_edit = False
    can_delete = True
    can_view_details = True

    column_list = [
        "id",
        "order",
        "amount",
        "method",
        "tracking_number",
        "receipt_image",
        "status",
        "reviewed_at",
    ]

    column_labels = {
        "id": "Payment ID",
        "order": "Order Number",
        "amount": "Amount",
        "method": "Payment Method",
        "tracking_number": "Tracking Number",
        "receipt_image": "Receipt",
        "status": "Payment Status",
        "reviewed_at": "Reviewed At",
    }

    column_formatters = {
        "order": format_payment_order,
        "receipt_image": format_payment_receipt,
        "status": format_payment_status,
    }

    column_details_list = [
        "id",
        "order",
        "amount",
        "method",
        "tracking_number",
        "receipt_image",
        "status",
        "created_at",
        "reviewed_at",
    ]

    column_formatters_detail = {
        "order": format_payment_order,
        "receipt_image": format_payment_receipt_detail,
        "status": format_payment_status,
    }

    column_searchable_list = [
        "tracking_number",
        "status",
        "method",
    ]

    column_filters = [
        "status",
        "method",
        "reviewed_at",
    ]

    column_sortable_list = [
        "id",
        "amount",
        "status",
        "reviewed_at",
    ]

    column_default_sort = ("id", True)

    def _redirect_after_action(self):
        if _is_safe_referrer(request.referrer):
            return redirect(request.referrer)
        return redirect(self.get_url(".index_view"))

    def _change_payment_status(self, payment_id, new_status):
        if not self.is_accessible():
            return self.inaccessible_callback("payment_action")

        payment = (
            Payment.query
            .filter_by(id=payment_id)
            .with_for_update()
            .populate_existing()
            .first()
        )

        if not payment:
            flash("Payment not found.", "danger")
            return self._redirect_after_action()

        order = payment.order

        if not order:
            flash("Related order not found.", "danger")
            return self._redirect_after_action()

        if new_status == "approved" and order.status == "rejected":
            flash("Cannot approve payment for a rejected order.", "warning")
            return self._redirect_after_action()

        if new_status == "rejected" and order.status in {"shipped", "delivered"}:
            flash("Cannot reject a payment after shipment.", "warning")
            return self._redirect_after_action()

        try:
            payment.status = new_status
            payment.reviewed_at = datetime.datetime.now(datetime.timezone.utc)

            db.session.flush()

            approved_payment = Payment.query.filter_by(
                order_id=order.id,
                status="approved",
            ).first()

            pending_payment = Payment.query.filter_by(
                order_id=order.id,
                status="pending",
            ).first()

            if approved_payment:
                order.payment_status = "paid"
                if order.status in {"awaiting_payment", "pending_review", "pending"}:
                    order.status = "processing"
            elif pending_payment:
                order.payment_status = "pending_review"
                if order.status == "processing":
                    order.status = "pending_review"
            else:
                order.payment_status = "failed"
                if order.status in {"processing", "pending_review", "pending"}:
                    order.status = "awaiting_payment"

            db.session.commit()
            flash(f"Payment successfully marked as {new_status}.", "success")

        except SQLAlchemyError:
            db.session.rollback()
            current_app.logger.exception(
                "Payment status update failed. Payment ID: %s",
                payment_id,
            )
            flash("Could not update payment status.", "danger")

        return self._redirect_after_action()

    @expose("/approve/<int:payment_id>/", methods=("POST",))
    def approve_payment(self, payment_id):
        return self._change_payment_status(payment_id, "approved")

    @expose("/reject/<int:payment_id>/", methods=("POST",))
    def reject_payment(self, payment_id):
        return self._change_payment_status(payment_id, "rejected")