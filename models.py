from datetime import datetime, timezone

from flask_login import UserMixin
from extensions import db


def current_time():
    return datetime.now(timezone.utc)


# ==========================================
# 1. AUTHORIZED OPERATORS
# ==========================================


class AuthorizedOperator(UserMixin, db.Model):
    __tablename__ = "authorized_operators"

    operator_id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=current_time)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    def get_id(self):
        return str(self.operator_id)
    

# ==========================================
# 2. KIOSK
# ==========================================

class Kiosk(db.Model):
    __tablename__ = "kiosks"

    kiosk_id = db.Column(db.Integer, primary_key=True)
    kiosk_code = db.Column(db.String(50), unique=True, nullable=False)
    kiosk_name = db.Column(db.String(100), nullable=False)
    location_description = db.Column(db.String(255))
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    bins = db.relationship("Bin", back_populates="kiosk")
    processing_events = db.relationship(
        "ProcessingEvent", back_populates="kiosk"
    )


# ==========================================
# 3. WASTE CATEGORIES
# ==========================================

class WasteCategory(db.Model):
    __tablename__ = "waste_categories"

    category_id = db.Column(db.Integer, primary_key=True)
    category_key = db.Column(db.String(50), unique=True, nullable=False)
    category_name = db.Column(db.String(100), unique=True, nullable=False)
    valuation_method = db.Column(db.String(30), nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    bins = db.relationship("Bin", back_populates="category")
    rates = db.relationship("JunkshopRate", back_populates="category")


# ==========================================
# 4. STATIONARY BINS / COMPARTMENTS
# ==========================================

class Bin(db.Model):
    __tablename__ = "bins"

    __table_args__ = (
        db.UniqueConstraint(
            "kiosk_id",
            "category_id",
            name="unique_kiosk_category_bin"
        ),
    )

    bin_id = db.Column(db.Integer, primary_key=True)
    kiosk_id = db.Column(
        db.Integer, db.ForeignKey("kiosks.kiosk_id"), nullable=False
    )
    category_id = db.Column(
        db.Integer, db.ForeignKey("waste_categories.category_id"),
        nullable=False
    )
    bin_code = db.Column(db.String(30), nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    kiosk = db.relationship("Kiosk", back_populates="bins")
    category = db.relationship("WasteCategory", back_populates="bins")


# ==========================================
# 5. JUNKSHOP RATES
# ==========================================

class JunkshopRate(db.Model):
    __tablename__ = "junkshop_rates"

    rate_id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(
        db.Integer, db.ForeignKey("waste_categories.category_id"),
        nullable=False
    )
    rate_amount = db.Column(db.Numeric(10, 2), nullable=False)
    unit = db.Column(db.String(20), nullable=False)
    effective_from = db.Column(db.DateTime(timezone=True), default=current_time)
    effective_to = db.Column(db.DateTime(timezone=True), nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    category = db.relationship("WasteCategory", back_populates="rates")


# ==========================================
# 6. PROCESSING EVENTS
# Records both successful and unsuccessful
# classification/sorting attempts.
# ==========================================

class ProcessingEvent(db.Model):
    __tablename__ = "processing_events"

    event_id = db.Column(db.String(100), primary_key=True)
    kiosk_id = db.Column(
        db.Integer, db.ForeignKey("kiosks.kiosk_id"), nullable=False
    )
    category_id = db.Column(
        db.Integer, db.ForeignKey("waste_categories.category_id"),
        nullable=True
    )

    predicted_label = db.Column(db.String(100), nullable=True)
    confidence = db.Column(db.Float, nullable=True)

    processing_status = db.Column(db.String(30), nullable=False)
    status_message = db.Column(db.String(255), nullable=True)

    recorded_at = db.Column(db.DateTime(timezone=True), default=current_time)
    sync_status = db.Column(
        db.String(20), default="pending", nullable=False
    )

    kiosk = db.relationship("Kiosk", back_populates="processing_events")
    transaction = db.relationship(
        "WasteTransaction", back_populates="processing_event",
        uselist=False
    )


# ==========================================
# 7. COMPLETED WASTE TRANSACTIONS
# Only successfully sorted accepted items
# are recorded here.
# ==========================================

class WasteTransaction(db.Model):
    __tablename__ = "waste_transactions"

    transaction_id = db.Column(db.Integer, primary_key=True)

    processing_event_id = db.Column(
        db.String(100),
        db.ForeignKey("processing_events.event_id"),
        unique=True,
        nullable=False
    )

    kiosk_id = db.Column(
        db.Integer, db.ForeignKey("kiosks.kiosk_id"), nullable=False
    )
    category_id = db.Column(
        db.Integer, db.ForeignKey("waste_categories.category_id"),
        nullable=False
    )
    bin_id = db.Column(
        db.Integer, db.ForeignKey("bins.bin_id"), nullable=False
    )
    rate_id = db.Column(
        db.Integer, db.ForeignKey("junkshop_rates.rate_id"),
        nullable=True
    )

    quantity = db.Column(db.Numeric(10, 3), nullable=True)
    unit = db.Column(db.String(20), nullable=True)
    estimated_value = db.Column(db.Numeric(10, 2), nullable=True)

    completed_at = db.Column(db.DateTime(timezone=True), default=current_time)
    sync_status = db.Column(
        db.String(20), default="pending", nullable=False
    )

    processing_event = db.relationship(
        "ProcessingEvent", back_populates="transaction"
    )
    weight_measurement = db.relationship(
        "WeightMeasurement", back_populates="transaction",
        uselist=False
    )


# ==========================================
# 8. WEIGHT MEASUREMENTS
# Used for plastic bottles and tin cans.
# ==========================================

class WeightMeasurement(db.Model):
    __tablename__ = "weight_measurements"

    measurement_id = db.Column(db.Integer, primary_key=True)

    transaction_id = db.Column(
        db.Integer,
        db.ForeignKey("waste_transactions.transaction_id"),
        unique=True,
        nullable=False
    )

    weight_before = db.Column(db.Float, nullable=False)
    weight_after = db.Column(db.Float, nullable=False)
    measured_weight = db.Column(db.Float, nullable=False)
    unit = db.Column(db.String(10), default="kg", nullable=False)

    calibrated_at = db.Column(db.DateTime(timezone=True), nullable=True)

    transaction = db.relationship(
        "WasteTransaction", back_populates="weight_measurement"
    )
