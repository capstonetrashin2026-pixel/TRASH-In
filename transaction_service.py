
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import math

from extensions import db

from models import (
    Kiosk,
    WasteCategory,
    Bin,
    JunkshopRate,
    ProcessingEvent,
    WasteTransaction,
    WeightMeasurement
)


# =====================================================
# TRASH-In TRANSACTION CONFIGURATION
# =====================================================

CENT = Decimal("0.01")
THREE_DECIMALS = Decimal("0.001")

VALID_MEASUREMENT_STATUSES = {
    "verified",
    "provisional",
    "unavailable"
}


# =====================================================
# CREATE COMPLETED WASTE TRANSACTION
# =====================================================

def create_completed_transaction(
    event_id,
    kiosk_id,
    category_key,
    weight_before=None,
    weight_after=None,
    bottle_count=None,
    confidence=None,
    measurement_status="verified",
    calculate_value=True
):

    try:

        # =============================================
        # 1. VALIDATE INPUTS
        # =============================================

        if not isinstance(event_id, str):

            raise ValueError(
                "Event ID must be a string."
            )

        event_id = event_id.strip()

        if not event_id or len(event_id) > 100:

            raise ValueError(
                "Invalid event ID."
            )

        if measurement_status not in VALID_MEASUREMENT_STATUSES:

            raise ValueError(
                "Invalid measurement status."
            )

        if not isinstance(calculate_value, bool):

            raise ValueError(
                "calculate_value must be boolean."
            )

        if confidence is not None:

            confidence = float(confidence)

            if (
                not math.isfinite(confidence)
                or not 0 <= confidence <= 1
            ):

                raise ValueError(
                    "Confidence must be between 0 and 1."
                )


        # =============================================
        # 2. VALIDATE KIOSK
        # =============================================

        kiosk = db.session.get(
            Kiosk,
            kiosk_id
        )

        if kiosk is None or not kiosk.is_active:

            raise ValueError(
                "Active kiosk not found."
            )


        # =============================================
        # 3. VALIDATE CATEGORY
        # =============================================

        category = WasteCategory.query.filter_by(
            category_key=category_key,
            is_active=True
        ).first()

        if category is None:

            raise ValueError(
                f"Invalid waste category: {category_key}"
            )


        method = category.valuation_method


        # =============================================
        # 4. DUPLICATE TRANSACTION PREVENTION
        # =============================================

        existing_event = db.session.get(
            ProcessingEvent,
            event_id
        )

        if existing_event is not None:

            if (
                existing_event.kiosk_id != kiosk_id
                or existing_event.category_id != category.category_id
            ):

                raise ValueError(
                    "Event ID belongs to another transaction."
                )

            existing_transaction = (
                WasteTransaction.query.filter_by(
                    processing_event_id=event_id
                ).first()
            )

            if existing_transaction is not None:

                print(
                    "Duplicate transaction prevented:",
                    event_id
                )

                return existing_transaction

            if existing_event.processing_status != "completed":

                raise ValueError(
                    "Existing processing event is not completed."
                )


        # =============================================
        # 5. VALIDATE COLLECTION BIN
        # =============================================

        waste_bin = Bin.query.filter_by(
            kiosk_id=kiosk_id,
            category_id=category.category_id,
            is_active=True
        ).first()

        if waste_bin is None:

            raise ValueError(
                "Active collection bin not found."
            )


        # =============================================
        # 6. INITIALIZE TRANSACTION DATA
        # =============================================

        quantity = None
        unit = None

        estimated_value = None
        applied_rate = None

        before = None
        after = None
        measured_weight = None

        measurement_saved = False


        # =============================================
        # 7. PLASTIC BOTTLE AND TIN CAN
        # WEIGHT-BASED RECORDING
        # =============================================

        if method == "PerKg":

            unit = "kg"

            # Missing or unavailable readings must not
            # prevent a successfully sorted item from
            # being recorded.

            if (
                measurement_status == "unavailable"
                or weight_before is None
                or weight_after is None
            ):

                measurement_status = "unavailable"

                quantity = None

                print(
                    f"WARNING: {category.category_name} "
                    "weight unavailable."
                )

                print(
                    "Transaction will be recorded "
                    "without weight or estimated value."
                )

            else:

                try:

                    before = Decimal(str(weight_before))
                    after = Decimal(str(weight_after))

                    if (
                        not before.is_finite()
                        or not after.is_finite()
                    ):

                        raise ValueError(
                            "Non-finite weight readings."
                        )

                    if measurement_status == "verified":

                        if before < 0 or after < 0:

                            raise ValueError(
                                "Verified weight readings "
                                "cannot be negative."
                            )

                    difference = after - before

                    if difference <= 0:

                        raise ValueError(
                            "Weight difference must be positive."
                        )

                    measured_weight = difference.quantize(
                        THREE_DECIMALS,
                        rounding=ROUND_HALF_UP
                    )

                    if measured_weight <= 0:

                        raise ValueError(
                            "Weight is below recording resolution."
                        )

                    if measured_weight >= Decimal("3.000"):

                        raise ValueError(
                            "Weight exceeds the single-item limit."
                        )

                    quantity = measured_weight

                    measurement_saved = True

                except (
                    InvalidOperation,
                    ValueError,
                    TypeError
                ) as weight_error:

                    # A failed measurement does not cancel
                    # the completed physical sorting cycle.

                    print(
                        "WARNING: Invalid weight measurement:",
                        str(weight_error)
                    )

                    print(
                        "Saving transaction without weight."
                    )

                    before = None
                    after = None
                    measured_weight = None

                    quantity = None

                    measurement_status = "unavailable"

                    measurement_saved = False


        # =============================================
        # 8. GLASS BOTTLE
        # PIECE-BASED RECORDING
        # =============================================

        elif method == "PerPiece":

            if bottle_count is None:

                raise ValueError(
                    "Glass bottle count is required."
                )

            count = Decimal(str(bottle_count))

            if (
                not count.is_finite()
                or count <= 0
                or count != count.to_integral_value()
            ):

                raise ValueError(
                    "Bottle count must be a positive "
                    "whole number."
                )

            quantity = count.quantize(
                THREE_DECIMALS
            )

            unit = "piece"


        # =============================================
        # 9. BIODEGRADABLE AND RESIDUAL WASTE
        # =============================================

        elif method == "None":

            quantity = Decimal("1.000")

            unit = "item"

            estimated_value = None


        else:

            raise ValueError(
                f"Unknown valuation method: {method}"
            )


        # =============================================
        # 10. CALCULATE ESTIMATED MONETARY VALUE
        # =============================================

        if (
            method in ("PerKg", "PerPiece")
            and quantity is not None
            and calculate_value
        ):

            applied_rate = (
                JunkshopRate.query.filter_by(
                    category_id=category.category_id,
                    is_active=True
                ).order_by(
                    JunkshopRate.effective_from.desc(),
                    JunkshopRate.rate_id.desc()
                ).first()
            )

            if applied_rate is not None:

                rate_amount = Decimal(
                    str(applied_rate.rate_amount)
                )

                if (
                    not rate_amount.is_finite()
                    or rate_amount <= 0
                    or applied_rate.unit != unit
                ):

                    print(
                        "WARNING: Invalid or mismatched "
                        "junkshop rate. Valuation skipped."
                    )

                    applied_rate = None

                else:

                    estimated_value = (
                        quantity * rate_amount
                    ).quantize(
                        CENT,
                        rounding=ROUND_HALF_UP
                    )

            else:

                print(
                    f"WARNING: No active rate for "
                    f"{category.category_name}."
                )

                print(
                    "Transaction will be saved "
                    "without estimated monetary value."
                )


        # =============================================
        # 11. PREPARE PROCESSING STATUS MESSAGE
        # =============================================

        if method == "PerKg":

            if measurement_status == "unavailable":

                status_message = (
                    "Sorted successfully. "
                    "Weight measurement unavailable. "
                    "Estimated value not calculated."
                )

            elif measurement_status == "provisional":

                status_message = (
                    "Sorted successfully. "
                    "Weight measurement is provisional; "
                    "installed-bin calibration is pending."
                )

            else:

                status_message = (
                    "Sorted successfully. "
                    "Weight recorded."
                )

        elif method == "PerPiece":

            status_message = (
                "Sorting completed successfully. "
                "Glass bottle counted by software."
            )

        else:

            status_message = (
                "Sorted successfully. "
                "No monetary valuation applicable."
            )


        if (
            method in ("PerKg", "PerPiece")
            and quantity is not None
            and calculate_value
            and estimated_value is None
        ):

            status_message += (
                " Estimated value unavailable "
                "because no valid active rate was applied."
            )


        # =============================================
        # 12. CREATE OR UPDATE PROCESSING EVENT
        # =============================================

        if existing_event is None:

            event = ProcessingEvent(

                event_id=event_id,

                kiosk_id=kiosk_id,

                category_id=category.category_id,

                predicted_label=category.category_name,

                confidence=confidence,

                processing_status="completed",

                status_message=status_message,

                sync_status="pending"
            )

            db.session.add(event)

            db.session.flush()

        else:

            event = existing_event

            event.status_message = status_message

            event.processing_status = "completed"

            event.predicted_label = category.category_name

            event.confidence = confidence

            event.sync_status = "pending"


        # =============================================
        # 13. CREATE WASTE TRANSACTION
        # =============================================

        transaction = WasteTransaction(

            processing_event_id=event.event_id,

            kiosk_id=kiosk_id,

            category_id=category.category_id,

            bin_id=waste_bin.bin_id,

            rate_id=(
                applied_rate.rate_id
                if applied_rate is not None
                else None
            ),

            quantity=quantity,

            unit=unit,

            estimated_value=estimated_value,

            sync_status="pending"
        )

        db.session.add(transaction)

        db.session.flush()


        # =============================================
        # 14. SAVE VALID WEIGHT MEASUREMENT ONLY
        # =============================================

        if (
            method == "PerKg"
            and measurement_saved
        ):

            measurement = WeightMeasurement(

                transaction_id=transaction.transaction_id,

                weight_before=float(before),

                weight_after=float(after),

                measured_weight=float(measured_weight),

                unit="kg",

                calibrated_at=None
            )

            db.session.add(measurement)


        # =============================================
        # 15. COMMIT DATABASE RECORDS
        # =============================================

        db.session.commit()

        print("\n" + "=" * 45)
        print("TRANSACTION RECORDED SUCCESSFULLY")
        print("=" * 45)

        print(
            "Transaction ID:",
            transaction.transaction_id
        )

        print(
            "Category:",
            category.category_name
        )

        print(
            "Quantity:",
            transaction.quantity
        )

        print(
            "Unit:",
            transaction.unit
        )

        print(
            "Estimated Monetary Value:",
            transaction.estimated_value
        )

        print(
            "Measurement Status:",
            measurement_status
        )

        print("=" * 45)

        return transaction


    # =============================================
    # DATABASE ERROR HANDLING
    # =============================================

    except Exception as error:

        db.session.rollback()

        print("\nTRANSACTION DATABASE ERROR")

        print(
            "Event ID:",
            event_id
        )

        print(
            "Error:",
            repr(error)
        )

        raise
