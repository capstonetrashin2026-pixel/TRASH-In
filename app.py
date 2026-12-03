import os
from decimal import Decimal, InvalidOperation

from flask import (
    Flask, render_template, request, redirect,
    url_for, flash, jsonify
)
from flask_login import (
    login_user, logout_user, login_required, current_user
)
from werkzeug.security import (
    check_password_hash, generate_password_hash
)
from sqlalchemy import func, or_, cast, String

from extensions import db, login_manager

app = Flask(__name__)

app.config["SECRET_KEY"] = os.environ.get(
    "SECRET_KEY",
    "temporary-development-key-change-before-deployment"
)
app.config["SQLALCHEMY_DATABASE_URI"] = (
    "sqlite:///" + os.path.join(
        app.instance_path, "trash_in.db"
    ).replace("\\", "/")
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

os.makedirs(app.instance_path, exist_ok=True)

db.init_app(app)
login_manager.init_app(app)

import models


RATE_UNITS = {
    "plastic_bottle": "kg",
    "tin_can": "kg",
    "glass_bottle": "piece"
}


def format_quantity(transaction, category, measurement):
    """Return a human-readable quantity using the category's valuation method."""
    if category.valuation_method == "PerKg":
        quantity = (
            measurement.measured_weight
            if measurement else transaction.quantity
        )
        return f"{float(quantity):.3f} kg" if quantity is not None else "—"

    if category.valuation_method == "PerPiece":
        quantity = int(transaction.quantity or 1)
        return f"{quantity} piece" if quantity == 1 else f"{quantity} pieces"

    return "1 item"


def format_value(transaction, category):
    if category.valuation_method == "None":
        return "Not applicable"
    if transaction.estimated_value is None:
        return "—"
    return f"₱{float(transaction.estimated_value):,.2f}"


def format_datetime(value):
    return value.strftime("%b %d, %Y • %I:%M %p") if value else "—"


@app.route("/")
def home():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        from models import AuthorizedOperator
        operator = AuthorizedOperator.query.filter_by(
            username=username
        ).first()

        if (
            operator
            and operator.is_active
            and check_password_hash(operator.password_hash, password)
        ):
            login_user(operator)
            flash("Welcome back!", "success")
            return redirect(url_for("dashboard"))

        flash("Invalid username or password.", "danger")

    return render_template("login.html")


@app.route("/dashboard")
@login_required
def dashboard():
    from models import (
        WasteTransaction, WasteCategory,
        WeightMeasurement, JunkshopRate
    )

    total_transactions = (
        db.session.query(func.count(WasteTransaction.transaction_id)).scalar() or 0
    )

    total_estimated_value = float(
        db.session.query(
            func.coalesce(func.sum(WasteTransaction.estimated_value), 0)
        ).scalar() or 0
    )

    def get_category_weight(category_key):
        result = (
            db.session.query(
                func.coalesce(func.sum(WeightMeasurement.measured_weight), 0)
            )
            .join(
                WasteTransaction,
                WeightMeasurement.transaction_id == WasteTransaction.transaction_id
            )
            .join(
                WasteCategory,
                WasteTransaction.category_id == WasteCategory.category_id
            )
            .filter(WasteCategory.category_key == category_key)
            .scalar()
        )
        return float(result or 0)

    def get_category_count(category_key):
        return (
            db.session.query(func.count(WasteTransaction.transaction_id))
            .join(
                WasteCategory,
                WasteTransaction.category_id == WasteCategory.category_id
            )
            .filter(WasteCategory.category_key == category_key)
            .scalar() or 0
        )

    current_rates = {}
    rate_rows = (
        db.session.query(JunkshopRate, WasteCategory)
        .join(WasteCategory, JunkshopRate.category_id == WasteCategory.category_id)
        .filter(
            JunkshopRate.is_active.is_(True),
            WasteCategory.category_key.in_(RATE_UNITS.keys())
        )
        .order_by(JunkshopRate.effective_from.desc())
        .all()
    )

    for rate, category in rate_rows:
        if category.category_key not in current_rates:
            current_rates[category.category_key] = {
                "rate_id": rate.rate_id,
                "category_name": category.category_name,
                "rate_amount": float(rate.rate_amount),
                "unit": rate.unit,
                "effective_from": format_datetime(rate.effective_from)
            }

    recent_rows = (
        db.session.query(WasteTransaction, WasteCategory, WeightMeasurement)
        .join(
            WasteCategory,
            WasteTransaction.category_id == WasteCategory.category_id
        )
        .outerjoin(
            WeightMeasurement,
            WasteTransaction.transaction_id == WeightMeasurement.transaction_id
        )
        .order_by(WasteTransaction.completed_at.desc())
        .limit(8)
        .all()
    )

    recent_transactions = []
    for transaction, category, measurement in recent_rows:
        recent_transactions.append({
            "transaction_id": transaction.transaction_id,
            "category_name": category.category_name,
            "quantity": format_quantity(transaction, category, measurement),
            "estimated_value": format_value(transaction, category),
            "completed_at": format_datetime(transaction.completed_at)
        })

    return render_template(
        "dashboard.html",
        operator=current_user,
        total_transactions=total_transactions,
        total_estimated_value=total_estimated_value,
        plastic_weight=get_category_weight("plastic_bottle"),
        tin_can_weight=get_category_weight("tin_can"),
        glass_bottle_count=get_category_count("glass_bottle"),
        biodegradable_count=get_category_count("biodegradable"),
        residual_count=get_category_count("residual"),
        recent_transactions=recent_transactions,
        current_rates=current_rates,
        open_rates=request.args.get("open_rates") == "1"
    )


@app.route("/transactions")
@login_required
def transaction_history():
    from models import WasteTransaction, WasteCategory, WeightMeasurement

    search_query = request.args.get("search", "").strip()
    selected_category = request.args.get("category", "").strip()
    page = max(request.args.get("page", 1, type=int), 1)
    per_page = 15

    categories = (
        WasteCategory.query
        .filter_by(is_active=True)
        .order_by(WasteCategory.category_name.asc())
        .all()
    )
    valid_keys = {category.category_key for category in categories}

    query = (
        db.session.query(WasteTransaction, WasteCategory, WeightMeasurement)
        .join(
            WasteCategory,
            WasteTransaction.category_id == WasteCategory.category_id
        )
        .outerjoin(
            WeightMeasurement,
            WasteTransaction.transaction_id == WeightMeasurement.transaction_id
        )
    )

    if search_query:
        pattern = f"%{search_query}%"
        query = query.filter(or_(
            cast(WasteTransaction.transaction_id, String).ilike(pattern),
            WasteCategory.category_name.ilike(pattern)
        ))

    if selected_category in valid_keys:
        query = query.filter(WasteCategory.category_key == selected_category)
    else:
        selected_category = ""

    pagination = (
        query.order_by(
            WasteTransaction.completed_at.desc(),
            WasteTransaction.transaction_id.desc()
        )
        .paginate(page=page, per_page=per_page, error_out=False)
    )

    transactions = []
    for transaction, category, measurement in pagination.items:
        transactions.append({
            "transaction_id": transaction.transaction_id,
            "category_name": category.category_name,
            "quantity": format_quantity(transaction, category, measurement),
            "estimated_value": format_value(transaction, category),
            "completed_at": format_datetime(transaction.completed_at),
            "sync_status": (transaction.sync_status or "unknown").replace("_", " ").title()
        })

    return render_template(
        "transaction_history.html",
        operator=current_user,
        transactions=transactions,
        categories=categories,
        pagination=pagination,
        search_query=search_query,
        selected_category=selected_category
    )


@app.route("/rates/update", methods=["POST"])
@login_required
def update_junkshop_rate():
    from models import WasteCategory, JunkshopRate, current_time

    category_key = request.form.get("category_key", "").strip()
    rate_input = request.form.get("rate_amount", "").strip()

    if category_key not in RATE_UNITS:
        flash("Invalid waste category selected.", "rate-danger")
        return redirect(url_for("dashboard", open_rates=1))

    category = WasteCategory.query.filter_by(
        category_key=category_key, is_active=True
    ).first()

    if category is None:
        flash("The selected waste category is unavailable.", "rate-danger")
        return redirect(url_for("dashboard", open_rates=1))

    try:
        new_amount = Decimal(rate_input)
        if not new_amount.is_finite() or new_amount <= 0:
            raise InvalidOperation
        new_amount = new_amount.quantize(Decimal("0.01"))
        if new_amount > Decimal("99999999.99"):
            raise InvalidOperation
    except (InvalidOperation, ValueError):
        flash("Please enter a valid rate greater than zero.", "rate-danger")
        return redirect(url_for("dashboard", open_rates=1))

    correct_unit = RATE_UNITS[category_key]
    active_rates = JunkshopRate.query.filter_by(
        category_id=category.category_id, is_active=True
    ).all()

    if len(active_rates) == 1:
        old = active_rates[0]
        if Decimal(old.rate_amount) == new_amount and old.unit == correct_unit:
            flash("The entered rate is already the current rate.", "rate-warning")
            return redirect(url_for("dashboard", open_rates=1))

    update_time = current_time()
    for old_rate in active_rates:
        old_rate.is_active = False
        old_rate.effective_to = update_time

    db.session.add(JunkshopRate(
        category_id=category.category_id,
        rate_amount=new_amount,
        unit=correct_unit,
        effective_from=update_time,
        effective_to=None,
        is_active=True
    ))

    try:
        db.session.commit()
        flash(f"{category.category_name} rate updated successfully.", "rate-success")
    except Exception:
        db.session.rollback()
        flash("Unable to save the new rate. Please try again.", "rate-danger")

    return redirect(url_for("dashboard", open_rates=1))


@app.route("/account/change-password", methods=["POST"])
@login_required
def change_password():
    from models import AuthorizedOperator

    current_password = request.form.get("current_password", "")
    new_password = request.form.get("new_password", "")
    confirm_password = request.form.get("confirm_password", "")

    operator = db.session.get(AuthorizedOperator, current_user.operator_id)

    if operator is None or not operator.is_active:
        flash("Your operator account could not be verified.", "danger")
        return redirect(url_for("dashboard"))

    if not check_password_hash(operator.password_hash, current_password):
        flash("Your current password is incorrect.", "danger")
        return redirect(url_for("dashboard", open_account=1))

    if len(new_password) < 8:
        flash("Your new password must contain at least 8 characters.", "danger")
        return redirect(url_for("dashboard", open_account=1))

    if new_password != confirm_password:
        flash("The new passwords do not match.", "danger")
        return redirect(url_for("dashboard", open_account=1))

    if check_password_hash(operator.password_hash, new_password):
        flash("Your new password must be different from your current password.", "warning")
        return redirect(url_for("dashboard", open_account=1))

    try:
        operator.password_hash = generate_password_hash(new_password)
        db.session.commit()
        flash("Your password has been changed successfully.", "success")
    except Exception:
        db.session.rollback()
        flash("Unable to change your password. Please try again.", "danger")

    return redirect(url_for("dashboard"))


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("You have successfully logged out.", "success")
    return redirect(url_for("login"))


@app.route("/health")
def health():
    return jsonify({
        "status": "online",
        "application": "TRASH-In",
        "message": "Flask server is working properly."
    })


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
