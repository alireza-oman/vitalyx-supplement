from io import BytesIO

from flask import current_app
from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileRequired
from PIL import Image, UnidentifiedImageError
from wtforms import FileField, StringField, SubmitField
from wtforms.validators import DataRequired, Length, Regexp, ValidationError


def _strip_filter(value):
    return value.strip() if isinstance(value, str) else value


class PaymentForm(FlaskForm):
    tracking_number = StringField(
        "Bank Transaction Reference Number",
        filters=[_strip_filter],
        validators=[
            DataRequired(message="Transaction reference number is required."),
            Length(min=4, max=100, message="Reference number must be between 4 and 100 characters."),
            Regexp(
                r"^[A-Za-z0-9\-_/]+$",
                message="Reference number can only contain letters, numbers, hyphens, underscores, or slashes.",
            ),
        ],
    )

    receipt_image = FileField(
        "Payment Receipt",
        validators=[
            FileRequired(message="Please upload your payment receipt image."),
            FileAllowed(
                ["jpg", "jpeg", "png", "webp"],
                "Only JPG, PNG, or WEBP image files are allowed.",
            ),
        ],
    )

    submit = SubmitField("Submit Payment")

    def validate_receipt_image(self, field):
        file_storage = field.data
        if not file_storage or not getattr(file_storage, "stream", None):
            return

        raw_bytes = file_storage.stream.read()
        file_storage.stream.seek(0)

        if not raw_bytes:
            raise ValidationError("The uploaded file is empty.")

        max_size = current_app.config.get("MAX_RECEIPT_SIZE", 5 * 1024 * 1024)
        if len(raw_bytes) > max_size:
            raise ValidationError("Receipt image must be smaller than 5 MB.")

        try:
            with Image.open(BytesIO(raw_bytes)) as img:
                img.verify()
        except (UnidentifiedImageError, OSError, ValueError):
            raise ValidationError("Invalid or corrupted image file. Please upload a valid receipt photo.")
        finally:
            file_storage.stream.seek(0)