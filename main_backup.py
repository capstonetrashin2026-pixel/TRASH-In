
import time
import uuid
import traceback

from object_detector import TrayObjectDetector
from ai.classifier import classify_image
from servo_module import WasteSorter
from weighing_module import WasteWeighing
from kiosk_state import update_state

from app import app
from models import Kiosk
from transaction_service import create_completed_transaction


# ==========================================
# SYSTEM CONFIGURATION
# ==========================================

KIOSK_CODE = "TRASH-IN-001"

CONFIDENCE_THRESHOLD = 0.80
MAX_CAPTURE_ATTEMPTS = 3

COMPLETION_DISPLAY_SECONDS = 2

CALCULATE_ESTIMATED_VALUE = True

CATEGORY_KEYS = {
    "Plastic Bottle": "plastic_bottle",
    "Glass Bottle": "glass_bottle",
    "Tin Can": "tin_can",
    "Residual Waste": "residual",
    "Biodegradable Waste": "biodegradable"
}

WEIGHT_CATEGORIES = {
    "Plastic Bottle",
    "Tin Can"
}

ACCEPTED_CATEGORIES = set(CATEGORY_KEYS)


# ==========================================
# SQLITE TRANSACTION RECORDER
# ==========================================

class SQLiteRecorder:

    def __init__(self):

        with app.app_context():

            kiosk = Kiosk.query.filter_by(
                kiosk_code=KIOSK_CODE,
                is_active=True
            ).first()

            if kiosk is None:

                raise RuntimeError(
                    f"Active kiosk not found: {KIOSK_CODE}"
                )

            self.kiosk_id = kiosk.kiosk_id

    def record(
        self,
        event_id,
        category,
        confidence,
        before_weight=None,
        after_weight=None,
        bottle_count=None,
        measurement_status=None
    ):

        if category in WEIGHT_CATEGORIES:

            measurement_status = (
                measurement_status or "unavailable"
            )

        else:

            measurement_status = "verified"

        with app.app_context():

            transaction = create_completed_transaction(

                event_id=event_id,

                kiosk_id=self.kiosk_id,

                category_key=CATEGORY_KEYS[category],

                weight_before=before_weight,

                weight_after=after_weight,

                bottle_count=bottle_count,

                confidence=confidence,

                measurement_status=measurement_status,

                calculate_value=CALCULATE_ESTIMATED_VALUE
            )

            return transaction


# ==========================================
# CENTRAL WASTE CONTROLLER
# ==========================================

class WasteController:

    def __init__(
        self,
        detector,
        sorter,
        weighing,
        recorder
    ):

        self.detector = detector
        self.sorter = sorter
        self.weighing = weighing
        self.recorder = recorder

        self.busy = False

    # ======================================
    # CLASSIFY WASTE
    # ======================================

    def classify_waste(self):

        last_result = None

        for attempt in range(
            1,
            MAX_CAPTURE_ATTEMPTS + 1
        ):

            update_state(
                "classifying" if attempt == 1
                else "retrying"
            )

            image_path = self.detector.capture_image()

            result = classify_image(image_path)

            if not isinstance(result, dict):
                continue

            last_result = result

            category = result.get(
                "predicted_class"
            )

            confidence = float(
                result.get("confidence", 0.0)
            )

            if category == "Unsupported":
                return result

            if (
                category in ACCEPTED_CATEGORIES
                and confidence >= CONFIDENCE_THRESHOLD
            ):

                return result

            if attempt < MAX_CAPTURE_ATTEMPTS:
                time.sleep(0.4)

        return last_result

    # ======================================
    # PROCESS ONE WASTE ITEM
    # ======================================

    def process_waste(self):

        if self.busy:
            return

        self.busy = True

        event_id = str(uuid.uuid4())

        sorted_successfully = False

        try:

            update_state("detecting")

            result = self.classify_waste()

            if result is None:

                update_state("uncertain")
                return

            category = result.get(
                "predicted_class"
            )

            confidence = float(
                result.get("confidence", 0.0)
            )

            # ---------------------------------
            # UNSUPPORTED WASTE
            # ---------------------------------

            if category == "Unsupported":

                update_state("unsupported")

                return

            # ---------------------------------
            # LOW CONFIDENCE
            # ---------------------------------

            if (
                category not in ACCEPTED_CATEGORIES
                or confidence < CONFIDENCE_THRESHOLD
            ):

                update_state("uncertain")

                return

            # ---------------------------------
            # ACCEPTED CLASSIFICATION
            # ---------------------------------

            update_state(
                "identified",
                category
            )

            before_weight = None
            after_weight = None
            bottle_count = None

            measurement_status = "verified"

            # ---------------------------------
            # PRE-SORTING WEIGHT BASELINE
            # ---------------------------------

            if category in WEIGHT_CATEGORIES:

                measurement_status = "unavailable"

                if self.weighing is not None:

                    try:

                        self.weighing.tare(category)

                        before_weight = 0.0

                    except Exception:

                        before_weight = None

            # ---------------------------------
            # SERVO SORTING
            # ---------------------------------

            update_state(
                "sorting",
                category
            )

            self.sorter.sort(category)

            sorted_successfully = True

            # ---------------------------------
            # POST-SORTING WEIGHT
            # ---------------------------------

            if category in WEIGHT_CATEGORIES:

                if (
                    self.weighing is not None
                    and before_weight is not None
                ):

                    try:

                        time.sleep(1)

                        after_weight = (
                            self.weighing.get_stable_weight(
                                category
                            )
                        )

                        measured_weight = (
                            after_weight - before_weight
                        )

                        if not 0.001 <= measured_weight < 3.0:

                            raise ValueError(
                                "Invalid single-item weight."
                            )

                        measurement_status = "provisional"

                    except Exception:

                        before_weight = None
                        after_weight = None

                        measurement_status = "unavailable"

                else:

                    measurement_status = "unavailable"

            # ---------------------------------
            # GLASS BOTTLE COUNT
            # ---------------------------------

            elif category == "Glass Bottle":

                bottle_count = 1

            # ---------------------------------
            # SQLITE RECORDING
            # ---------------------------------

            update_state(
                "recording",
                category
            )

            transaction = self.recorder.record(

                event_id=event_id,

                category=category,

                confidence=confidence,

                before_weight=before_weight,

                after_weight=after_weight,

                bottle_count=bottle_count,

                measurement_status=measurement_status
            )

            # ---------------------------------
            # COMPLETION FEEDBACK
            # ---------------------------------

            update_state(
                "completed",
                category
            )

            print(
                f"Processing complete: {category} | "
                f"Transaction #{transaction.transaction_id}"
            )

            time.sleep(
                COMPLETION_DISPLAY_SECONDS
            )

        except KeyboardInterrupt:

            raise

        except Exception as error:

            update_state("fault")

            print(
                "Processing error:",
                repr(error)
            )

            traceback.print_exc()

            raise

        finally:

            self.busy = False

    # ======================================
    # CONTINUOUS AUTOMATIC OPERATION
    # ======================================

    def run(self):

        update_state("starting")

        # Home the sorting mechanism.

        self.sorter.home()

        time.sleep(1)

        # Establish initial empty-tray reference.

        self.detector.initialize_background()

        update_state("ready")

        print("TRASH-In automatic operation started.")

        while True:

            try:

                # Wait for a change in the tray image.
                # The detector applies the 5-second
                # monitoring interval and 2-second
                # settling delay.

                update_state("ready")

                self.detector.wait_for_item()

                # Classify, sort, and record.

                self.process_waste()

                # Wait 5 seconds before establishing
                # the next tray reference.

                self.detector.wait_until_removed()

                update_state("ready")

            except KeyboardInterrupt:

                raise

            except Exception as error:

                update_state("fault")

                print(
                    "Automatic cycle error:",
                    repr(error)
                )

                traceback.print_exc()

                # Stop safely if the servo has faulted.

                if getattr(
                    self.sorter,
                    "faulted",
                    False
                ):

                    print("Servo fault. Stopping operation.")

                    break

                # Stop if the camera is unavailable.

                if self.detector.camera is None:

                    print("Camera unavailable. Stopping operation.")

                    break

                # Do not automatically repeat a failed
                # physical sorting or recording operation.
                # Inspect before restarting.

                break


# ==========================================
# HARDWARE INITIALIZATION AND SHUTDOWN
# ==========================================

def main():

    detector = None
    sorter = None
    weighing = None

    try:

        update_state("starting")

        # ---------------------------------
        # DATABASE
        # ---------------------------------

        recorder = SQLiteRecorder()

        # ---------------------------------
        # SERVO
        # ---------------------------------

        sorter = WasteSorter()

        # ---------------------------------
        # LOAD CELLS
        # ---------------------------------

        try:

            weighing = WasteWeighing()

        except Exception as error:

            weighing = None

            print(
                "Weighing unavailable:",
                repr(error)
            )

        # ---------------------------------
        # CAMERA
        # ---------------------------------

        detector = TrayObjectDetector()

        # ---------------------------------
        # CONTROLLER
        # ---------------------------------

        controller = WasteController(

            detector=detector,

            sorter=sorter,

            weighing=weighing,

            recorder=recorder
        )

        # ---------------------------------
        # AUTOMATIC OPERATION
        # ---------------------------------

        controller.run()

    except KeyboardInterrupt:

        print("TRASH-In stopped by operator.")

    except Exception as error:

        update_state("fault")

        print(
            "System initialization error:",
            repr(error)
        )

        traceback.print_exc()

    finally:

        # ---------------------------------
        # RELEASE CAMERA
        # ---------------------------------

        if detector is not None:

            detector.close()

        # ---------------------------------
        # RELEASE SERVO
        # ---------------------------------

        if sorter is not None:

            sorter.close()

        # ---------------------------------
        # RELEASE LOAD CELLS
        # ---------------------------------

        if weighing is not None:

            weighing.close()

        update_state("fault")

        print("TRASH-In shutdown complete.")


# ==========================================
# ENTRY POINT
# ==========================================

if __name__ == "__main__":

    main()
