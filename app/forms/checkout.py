from flask_wtf import FlaskForm
from wtforms import StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Length, Regexp


def _strip_filter(value):
    return value.strip() if isinstance(value, str) else value


class CheckoutForm(FlaskForm):
    recipient_name = StringField(
        "Recipient Name",
        filters=[_strip_filter],
        validators=[
            DataRequired(message="Recipient name is required."),
            Length(min=2, max=120),
        ],
    )

    phone = StringField(
        "Phone Number",
        filters=[_strip_filter],
        validators=[
            DataRequired(message="Phone number is required."),
            Length(min=7, max=20),
            Regexp(
                r"^[0-9+\-() ]+$",
                message="Enter a valid phone number.",
            ),
        ],
    )

    postal_code = StringField(
        "Postal Code",
        filters=[_strip_filter],
        validators=[
            DataRequired(message="Postal code is required."),
            Length(min=3, max=20),
        ],
    )

    shipping_address = TextAreaField(
        "Shipping Address",
        filters=[_strip_filter],
        validators=[
            DataRequired(message="Shipping address is required."),
            Length(min=10, max=2000),
        ],
    )

    submit = SubmitField("Place Order")