
import time
import numpy as np

from picamera2 import Picamera2


# ==========================================
# TRASH-In AUTOMATIC OBJECT DETECTOR
# ==========================================

CAMERA_SIZE = (1280, 720)

# Automatic timing
CAMERA_INTERVAL_SECONDS = 5
SETTLING_DELAY_SECONDS = 2
REMOVAL_DELAY_SECONDS = 5

# Detection settings
PIXEL_THRESHOLD = 25
MIN_OBJECT_AREA = 2500

# Empty-tray calibration
BACKGROUND_SAMPLES = 3
BACKGROUND_DELAY = 0.2


class TrayObjectDetector:

    def __init__(self):

        self.camera = None
        self.background = None
        self.object_present = False

        try:

            self.camera = Picamera2()

            config = self.camera.create_video_configuration(
                main={
                    "size": CAMERA_SIZE,
                    "format": "RGB888"
                }
            )

            self.camera.configure(config)
            self.camera.start()

            time.sleep(2)

        except Exception:

            self.close()
            raise

    # ======================================
    # CAPTURE CAMERA FRAME IN MEMORY
    # ======================================

    def capture_frame(self):

        if self.camera is None:

            raise RuntimeError(
                "Camera is unavailable."
            )

        return self.camera.capture_array()

    # ======================================
    # CAPTURE WASTE IMAGE FOR AI
    # NO IMAGE FILE IS SAVED
    # ======================================

    def capture_image(self):

        if self.camera is None:

            raise RuntimeError(
                "Camera is unavailable."
            )

        return self.capture_frame()

    # ======================================
    # PREPARE CAMERA FRAME
    # ======================================

    def prepare_frame(self, frame):

        frame = np.asarray(frame)

        if (
            frame.ndim != 3
            or frame.shape[2] < 3
        ):

            raise ValueError(
                "Invalid camera frame."
            )

        # Convert RGB to grayscale.

        gray = (
            0.299 * frame[:, :, 0].astype(np.float32)
            + 0.587 * frame[:, :, 1].astype(np.float32)
            + 0.114 * frame[:, :, 2].astype(np.float32)
        )

        # Simple 3x3 noise reduction without OpenCV.

        padded = np.pad(
            gray,
            1,
            mode="edge"
        )

        blurred = (
            padded[:-2, :-2]
            + padded[:-2, 1:-1]
            + padded[:-2, 2:]
            + padded[1:-1, :-2]
            + padded[1:-1, 1:-1]
            + padded[1:-1, 2:]
            + padded[2:, :-2]
            + padded[2:, 1:-1]
            + padded[2:, 2:]
        ) / 9.0

        return blurred.astype(np.uint8)

    # ======================================
    # EMPTY-TRAY BACKGROUND CALIBRATION
    # ======================================

    def initialize_background(self):

        if self.camera is None:

            raise RuntimeError(
                "Camera is unavailable during calibration."
            )

        samples = []

        for _ in range(BACKGROUND_SAMPLES):

            frame = self.prepare_frame(
                self.capture_frame()
            )

            samples.append(frame)

            time.sleep(BACKGROUND_DELAY)

        self.background = np.median(
            np.stack(samples),
            axis=0
        ).astype(np.uint8)

        self.object_present = False

        return True

    # ======================================
    # DETECT WASTE USING FRAME COMPARISON
    # ======================================

    def detect_object(self):

        if self.background is None:

            raise RuntimeError(
                "Empty-tray background is not initialized."
            )

        current_frame = self.prepare_frame(
            self.capture_frame()
        )

        difference = np.abs(
            current_frame.astype(np.int16)
            - self.background.astype(np.int16)
        )

        changed_pixels = np.count_nonzero(
            difference > PIXEL_THRESHOLD
        )

        return changed_pixels >= MIN_OBJECT_AREA

    # ======================================
    # WAIT FOR NEW WASTE
    # ======================================

    def wait_for_item(self):

        if self.background is None:

            self.initialize_background()

        while True:

            # Check camera every five seconds.

            time.sleep(CAMERA_INTERVAL_SECONDS)

            detected = self.detect_object()

            if not detected:

                continue

            # Allow deposited waste to settle.

            time.sleep(SETTLING_DELAY_SECONDS)

            # Confirm object is still present.

            if self.detect_object():

                self.object_present = True

                return True

    # ======================================
    # WAIT FOR WASTE REMOVAL
    # ======================================

    def wait_until_removed(self):

        while True:

            # Automatic five-second removal timer.

            time.sleep(REMOVAL_DELAY_SECONDS)

            # Allow the tray to settle.

            time.sleep(SETTLING_DELAY_SECONDS)

            # Check whether the previous object
            # has actually left the tray.

            if self.detect_object():

                continue

            # Establish a new empty-tray reference.

            self.initialize_background()

            self.object_present = False

            return True

    # ======================================
    # RELEASE CAMERA
    # ======================================

    def close(self):

        if self.camera is not None:

            try:

                self.camera.stop()

            except Exception:

                pass

            try:

                self.camera.close()

            except Exception:

                pass

            self.camera = None

        self.background = None


# ==========================================
# INDEPENDENT OBJECT DETECTOR TEST
# ==========================================

if __name__ == "__main__":

    detector = TrayObjectDetector()

    try:

        print("Keep the tray empty.")

        detector.initialize_background()

        print("TRASH-In camera monitoring started.")

        while True:

            detector.wait_for_item()

            print("WASTE DETECTED.")

            # This test does not save any image.

            detector.wait_until_removed()

            print("TRAY CLEARED.")
            print("READY FOR NEXT ITEM.")

    except KeyboardInterrupt:

        print("\nObject detector stopped.")

    finally:

        detector.close()
