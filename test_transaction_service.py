
from datetime import datetime
from decimal import Decimal

from flask import Flask

from extensions import db
from models import (
    Kiosk,
    WasteCategory,
    Bin,
    JunkshopRate,
    WasteTransaction,
)
from transaction_service import create_completed_transaction


# ============================================================
# TEST APPLICATION AND TEMPORARY DATABASE
# ============================================================

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["TESTING"] = True

db.init_app(app)


# ============================================================
# DATABASE SETUP
# ============================================================

def setup_test_database():
    db.create_all()

    kiosk = Kiosk(
        kiosk_code="TEST-KIOSK-001",
        kiosk_name="Test TRASH-In Kiosk",
        location_description="Temporary test kiosk",
        is_active=True,
    )
    db.session.add(kiosk)
    db.session.flush()

    categories = [
        WasteCategory(
            category_key="plastic_bottle",
            category_name="Plastic Bottle",
            valuation_method="PerKg",
            is_active=True,
        ),
        WasteCategory(
            category_key="glass_bottle",
            category_name="Glass Bottle",
            valuation_method="PerPiece",
            is_active=True,
        ),
        WasteCategory(
            category_key="tin_can",
            category_name="Tin Can",
            valuation_method="PerKg",
            is_active=True,
        ),
        WasteCategory(
            category_key="residual",
            category_name="Residual Waste",
            valuation_method="None",
            is_active=True,
        ),
        WasteCategory(
            category_key="biodegradable",
            category_name="Biodegradable Waste",
            valuation_method="None",
            is_active=True,
        ),
    ]

    db.session.add_all(categories)
    db.session.flush()

    rates = {
        "plastic_bottle": (Decimal("6.00"), "kg"),
        "tin_can": (Decimal("6.00"), "kg"),
        "glass_bottle": (Decimal("1.50"), "piece"),
    }

    for category in categories:
        bin_record = Bin(
            kiosk_id=kiosk.kiosk_id,
            category_id=category.category_id,
            bin_code=f"TEST-BIN-{category.category_key.upper()}",
            is_active=True,
        )
        db.session.add(bin_record)

        if category.category_key in rates:
            amount, unit = rates[category.category_key]

            rate = JunkshopRate(
                category_id=category.category_id,
                rate_amount=amount,
                unit=unit,
                effective_from=datetime.utcnow(),
                effective_to=None,
                is_active=True,
            )
            db.session.add(rate)

    db.session.commit()

    return kiosk


# ============================================================
# TRANSACTION TESTS
# ============================================================

with app.app_context():

    kiosk = setup_test_database()

    print("\nTRANSACTION SERVICE TEST RESULTS")
    print("=" * 55)

    # --------------------------------------------------------
    # 1. PLASTIC BOTTLE
    # --------------------------------------------------------

    plastic_transaction = create_completed_transaction(
        event_id="TEST-EVENT-001",
        kiosk_id=kiosk.kiosk_id,
        category_key="plastic_bottle",
        weight_before=0.000,
        weight_after=2.000,
        confidence=0.95,
    )

    print("\nCategory: Plastic Bottle")
    print("Transaction ID:", plastic_transaction.transaction_id)
    print("Quantity:", plastic_transaction.quantity, plastic_transaction.unit)
    print("Estimated Value:", plastic_transaction.estimated_value)

    # --------------------------------------------------------
    # 2. TIN CAN
    # --------------------------------------------------------

    tin_transaction = create_completed_transaction(
        event_id="TEST-EVENT-002",
        kiosk_id=kiosk.kiosk_id,
        category_key="tin_can",
        weight_before=0.000,
        weight_after=1.500,
        confidence=0.93,
    )

    print("\nCategory: Tin Can")
    print("Transaction ID:", tin_transaction.transaction_id)
    print("Quantity:", tin_transaction.quantity, tin_transaction.unit)
    print("Estimated Value:", tin_transaction.estimated_value)

    # --------------------------------------------------------
    # 3. GLASS BOTTLE
    # --------------------------------------------------------

    glass_transaction = create_completed_transaction(
        event_id="TEST-EVENT-003",
        kiosk_id=kiosk.kiosk_id,
        category_key="glass_bottle",
        bottle_count=3,
        confidence=0.97,
    )

    print("\nCategory: Glass Bottle")
    print("Transaction ID:", glass_transaction.transaction_id)
    print("Quantity:", glass_transaction.quantity, glass_transaction.unit)
    print("Estimated Value:", glass_transaction.estimated_value)

    # --------------------------------------------------------
    # 4. BIODEGRADABLE WASTE
    # --------------------------------------------------------

    biodegradable_transaction = create_completed_transaction(
        event_id="TEST-EVENT-004",
        kiosk_id=kiosk.kiosk_id,
        category_key="biodegradable",
        confidence=0.91,
    )

    print("\nCategory: Biodegradable Waste")
    print("Transaction ID:", biodegradable_transaction.transaction_id)
    print("Quantity:", biodegradable_transaction.quantity, biodegradable_transaction.unit)
    print("Estimated Value:", biodegradable_transaction.estimated_value)

    # --------------------------------------------------------
    # 5. RESIDUAL WASTE
    # --------------------------------------------------------

    residual_transaction = create_completed_transaction(
        event_id="TEST-EVENT-005",
        kiosk_id=kiosk.kiosk_id,
        category_key="residual",
        confidence=0.90,
    )

    print("\nCategory: Residual Waste")
    print("Transaction ID:", residual_transaction.transaction_id)
    print("Quantity:", residual_transaction.quantity, residual_transaction.unit)
    print("Estimated Value:", residual_transaction.estimated_value)

    # --------------------------------------------------------
    # 6. DUPLICATE PREVENTION TEST
    # --------------------------------------------------------

    print("\n" + "=" * 55)
    print("DUPLICATE PREVENTION TEST")

    original = create_completed_transaction(
        event_id="TEST-EVENT-001",
        kiosk_id=kiosk.kiosk_id,
        category_key="plastic_bottle",
        weight_before=0.000,
        weight_after=2.000,
        confidence=0.95,
    )

    total_transactions = WasteTransaction.query.count()

    print("Original transaction ID:", original.transaction_id)
    print("Total transactions after duplicate attempt:", total_transactions)

    assert total_transactions == 5, "Duplicate transaction was created!"

    print("PASS: Duplicate transaction was prevented.")

    # --------------------------------------------------------
    # FINAL RESULT
    # --------------------------------------------------------

    print("\n" + "=" * 55)
    print("ALL TRANSACTION TESTS FINISHED.")
    print("Total transactions:", total_transactions)
    print("Temporary test database will be discarded.")
