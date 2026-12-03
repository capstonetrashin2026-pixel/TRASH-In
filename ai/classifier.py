import json
from pathlib import Path

import numpy as np
from PIL import Image

from ai_edge_litert.interpreter import Interpreter


# =====================================================
# PATH CONFIGURATION
# =====================================================

AI_DIR = Path(__file__).resolve().parent

MODEL_PATH = AI_DIR / "models" / "TRASH_In_final_float32.tflite"
CLASS_NAMES_PATH = AI_DIR / "class_names.json"
MODEL_CONFIG_PATH = AI_DIR / "model_config.json"


# =====================================================
# LOAD CONFIGURATION
# =====================================================

with open(CLASS_NAMES_PATH, "r", encoding="utf-8") as file:
    class_data = json.load(file)

CLASS_NAMES = class_data["class_names"]

with open(MODEL_CONFIG_PATH, "r", encoding="utf-8") as file:
    MODEL_CONFIG = json.load(file)

IMAGE_SIZE = tuple(MODEL_CONFIG["input_size"])

CONFIDENCE_THRESHOLD = float(
    MODEL_CONFIG["confidence_threshold"]
)

UNSUPPORTED_INDEX = CLASS_NAMES.index("Unsupported")


# =====================================================
# INITIALIZE TFLITE MODEL
# =====================================================

if not MODEL_PATH.exists():
    raise FileNotFoundError(
        f"AI model not found: {MODEL_PATH}"
    )

interpreter = Interpreter(
    model_path=str(MODEL_PATH)
)

interpreter.allocate_tensors()

input_details = interpreter.get_input_details()
output_details = interpreter.get_output_details()

input_index = input_details[0]["index"]
output_index = output_details[0]["index"]

print("TRASH-In AI CLASSIFIER INITIALIZED")
print("---------------------------------")
print("Model:", MODEL_PATH.name)
print("Classes:", len(CLASS_NAMES))
print("Input shape:", input_details[0]["shape"])
print("Input type:", input_details[0]["dtype"])


# =====================================================
# IMAGE PREPROCESSING
# =====================================================

def preprocess_image(image_path):

    with Image.open(image_path) as image:

        image = image.convert("RGB")

        image_array = np.asarray(
            image,
            dtype=np.float32
        )

    original_height, original_width, _ = image_array.shape

    target_height, target_width = IMAGE_SIZE

    # TensorFlow-style half-pixel coordinates.

    y = (
        (np.arange(target_height, dtype=np.float32) + 0.5)
        * original_height / target_height
    ) - 0.5

    x = (
        (np.arange(target_width, dtype=np.float32) + 0.5)
        * original_width / target_width
    ) - 0.5

    y = np.clip(y, 0, original_height - 1)
    x = np.clip(x, 0, original_width - 1)

    y0 = np.floor(y).astype(np.int32)
    x0 = np.floor(x).astype(np.int32)

    y1 = np.minimum(y0 + 1, original_height - 1)
    x1 = np.minimum(x0 + 1, original_width - 1)

    y_weight = (y - y0)[:, None, None]
    x_weight = (x - x0)[None, :, None]

    # Bilinear interpolation.

    top_left = image_array[y0[:, None], x0[None, :]]
    top_right = image_array[y0[:, None], x1[None, :]]

    bottom_left = image_array[y1[:, None], x0[None, :]]
    bottom_right = image_array[y1[:, None], x1[None, :]]

    top = (
        top_left * (1 - x_weight)
        + top_right * x_weight
    )

    bottom = (
        bottom_left * (1 - x_weight)
        + bottom_right * x_weight
    )

    resized = (
        top * (1 - y_weight)
        + bottom * y_weight
    )

    # MobileNetV2 normalization: [-1, 1].

    resized = (resized / 127.5) - 1.0

    resized = np.expand_dims(resized, axis=0)

    return resized.astype(np.float32)


# =====================================================
# CLASSIFICATION
# =====================================================

def classify_image(image_path):

    image_array = preprocess_image(image_path)

    interpreter.set_tensor(
        input_index,
        image_array
    )

    interpreter.invoke()

    predictions = interpreter.get_tensor(
        output_index
    )[0]

    predicted_index = int(np.argmax(predictions))

    predicted_class = CLASS_NAMES[predicted_index]

    confidence = float(
        predictions[predicted_index]
    )

    # Reject predictions classified as Unsupported.

    if predicted_index == UNSUPPORTED_INDEX:

        decision = "UNSUPPORTED"

    # Low-confidence predictions must not trigger sorting.

    elif confidence < CONFIDENCE_THRESHOLD:

        decision = "REVIEW"

    else:

        decision = "ELIGIBLE_FOR_VALIDATION"

    probabilities = {
        CLASS_NAMES[index]: float(probability)
        for index, probability in enumerate(predictions)
    }

    return {
        "predicted_class": predicted_class,
        "class_index": predicted_index,
        "confidence": confidence,
        "confidence_percentage": round(
            confidence * 100, 2
        ),
        "decision": decision,
        "class_probabilities": probabilities
    }


# =====================================================
# TESTING
# =====================================================

if __name__ == "__main__":

    print("\nTRASH-In AI CLASSIFIER TEST")
    print("---------------------------------")

    image_path = input(
        "Enter the path of a test image: "
    ).strip().strip('"')

    if not Path(image_path).exists():

        print("ERROR: Image file does not exist.")

    else:

        result = classify_image(image_path)

        print("\nCLASSIFICATION RESULT")
        print("---------------------------------")

        print(
            "Predicted Class:",
            result["predicted_class"]
        )

        print(
            "Confidence:",
            f'{result["confidence_percentage"]}%'
        )

        print(
            "Decision:",
            result["decision"]
        )

        print("\nCLASS PROBABILITIES")

        for class_name, probability in (
            result["class_probabilities"].items()
        ):

            print(
                f"{class_name}: {probability * 100:.2f}%"
            )