import time
import uuid
from datetime import datetime, timezone

from kiosk_state import update_state


# ==========================================
# SYSTEM CONFIGURATION
# ==========================================

CONFIDENCE_THRESHOLD = 0.80

MAX_CAPTURE_ATTEMPTS = 3

COMPLETION_DISPLAY_SECONDS = 4

KIOSK_CODE = "TRASH-IN-001"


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


BIN_POSITIONS = {
    "Plastic Bottle": {
        "rotation": 0,
        "tilt": 185
    },

    "Glass Bottle": {
        "rotation": 175,
        "tilt": 0
    },

    "Tin Can": {
        "rotation": 85,
        "tilt": 185
    },

    "Residual Waste": {
        "rotation": 0,
        "tilt": 0
    },

    "Biodegradable Waste": {
        "rotation": 240,
        "tilt": 170
    }
}


# ==========================================
# CENTRAL WASTE PROCESSING CONTROLLER
# ==========================================

class WasteController:

    def __init__(
        self,
        camera,
        classifier,
        sorter,
        weighing,
        recorder,
        trigger
    ):

        self.camera = camera
        self.classifier = classifier
        self.sorter = sorter
        self.weighing = weighing
        self.recorder = recorder
        self.trigger = trigger

        self.busy = False


    def classify_waste(self):

        last_result = None

        for attempt in range(MAX_CAPTURE_ATTEMPTS):

            if attempt == 0:
                update_state("classifying")

            else:
                update_state("retrying")
                time.sleep(1)

            image_path = self.camera.capture_image()

            result = self.classifier(image_path)

            last_result = result

            category = result["predicted_class"]

            confidence = float(result["confidence"])

            print(
                f"Attempt {attempt + 1}: "
                f"{category} | "
                f"{confidence * 100:.2f}%"
            )

            if (
                category in CATEGORY_KEYS
                and confidence >= CONFIDENCE_THRESHOLD
            ):

                return result

            if (
                category == "Unsupported"
                and confidence >= CONFIDENCE_THRESHOLD
            ):

                return result

        return last_result


    def process_waste(self):

        if self.busy:
            return

        self.busy = True

        event_id = str(uuid.uuid4())

        started_at = datetime.now(timezone.utc)

        try:

            update_state("detecting")

            result = self.classify_waste()

            if result is None:

                update_state("uncertain")
                self.trigger.wait_until_removed()
                return

            category = result["predicted_class"]

            confidence = float(result["confidence"])

            # Reject unsupported items.

            if category == "Unsupported":

                update_state("unsupported")
                self.trigger.wait_until_removed()
                return

            # Reject unresolved classifications.

            if (
                category not in CATEGORY_KEYS
                or confidence < CONFIDENCE_THRESHOLD
            ):

                update_state("uncertain")
                self.trigger.wait_until_removed()
                return

            update_state("identified", category)

            time.sleep(1)

            before_weight = None
            after_weight = None

            # Obtain initial weight for measured bins.

            if category in WEIGHT_CATEGORIES:

                before_weight = (
                    self.weighing.read_stable_weight(
                        category
                    )
                )

            # Perform the verified sorting sequence.

            update_state("sorting", category)

            self.sorter.sort(category)

            # Determine quantity after sorting.

            if category in WEIGHT_CATEGORIES:

                after_weight = (
                    self.weighing.read_stable_weight(
                        category
                    )
                )

                quantity = after_weight - before_weight

                if not 0 < quantity < 3:

                    raise ValueError(
                        "Invalid measured weight difference."
                    )

                unit = "kg"

            elif category == "Glass Bottle":

                quantity = 1
                unit = "piece"

            else:

                quantity = 1
                unit = "item"

            # Record the completed transaction.

            update_state("recording", category)

            self.recorder.record(
                event_id=event_id,
                kiosk_code=KIOSK_CODE,
                category_key=CATEGORY_KEYS[category],
                confidence=confidence,
                quantity=quantity,
                unit=unit,
                before_weight=before_weight,
                after_weight=after_weight,
                started_at=started_at,
                completed_at=datetime.now(timezone.utc)
            )

            update_state("completed", category)

            print(
                f"Transaction completed: {event_id}"
            )

            time.sleep(COMPLETION_DISPLAY_SECONDS)

            self.trigger.wait_until_removed()

        except Exception as error:

            update_state("fault")

            print(
                f"Processing fault for {event_id}: "
                f"{error}"
            )

            # Stop rather than processing another item
            # after an unresolved hardware/database fault.

            raise

        finally:

            self.busy = False


    def run(self):

        update_state("starting")

        try:

            while True:

                update_state("ready")

                should_continue = (
                    self.trigger.wait_for_item()
                )

                if not should_continue:
                    break

                self.process_waste()

        except KeyboardInterrupt:

            print("\nController stopped.")

        finally:

            update_state("fault")
            self.camera.close()


# ==========================================
# MANUAL TRIGGER FOR INITIAL TESTING
# ==========================================

class ManualTrigger:

    def wait_for_item(self):

        command = input(
            "\nPlace one item and press Enter "
            "or type q to quit: "
        )

        return command.strip().lower() != "q"


    def wait_until_removed(self):

        input(
            "Confirm that the tray is empty, "
            "then press Enter: "
        )


if __name__ == "__main__":

    print(
        "Controller logic prepared. "
        "Hardware and transaction adapters "
        "must be connected before operation."
    )