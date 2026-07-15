"""Image preprocessing pipeline (`OCR_DESIGN.md` §3).

Each step is a discrete, pure(-ish — OpenCV mutates arrays in place in a
few spots, always on a copy) function operating on a `numpy.ndarray`
(BGR, `uint8`), independently unit-testable without any OCR engine.
Decoding uses Pillow (reliable across PNG/JPEG/WEBP/BMP/TIFF — OpenCV's
own `imdecode` has inconsistent codec support for WEBP/TIFF depending on
build) and converts to an OpenCV-compatible array for every subsequent
step.

Every step degrades gracefully: a failed boundary/skew detection just
skips that step rather than raising — preprocessing failures are
accuracy-affecting, never pipeline-fatal (per this milestone's design
explanation).
"""

import io

import cv2
import numpy as np
from PIL import Image


class PreprocessingError(Exception):
    """Raised only for a genuinely unreadable/corrupt image — every other
    step failure is swallowed and logged as a skip, not raised."""


def decode_image(image_bytes: bytes) -> np.ndarray:
    try:
        with Image.open(io.BytesIO(image_bytes)) as pil_image:
            rgb_image = pil_image.convert("RGB")
            array = np.array(rgb_image)
    except Exception as exc:
        raise PreprocessingError(f"Could not decode image: {exc}") from exc
    return cv2.cvtColor(array, cv2.COLOR_RGB2BGR)


def encode_image(image: np.ndarray) -> bytes:
    success, buffer = cv2.imencode(".png", image)
    if not success:
        raise PreprocessingError("Could not encode preprocessed image")
    return bytes(buffer)


def validate_resolution(image: np.ndarray, *, min_px: int) -> None:
    height, width = image.shape[:2]
    if width < min_px or height < min_px:
        raise PreprocessingError(
            f"Image resolution {width}x{height} is below the minimum {min_px}px"
        )


def deskew(image: np.ndarray) -> np.ndarray:
    """Correct rotation via the minimum-area bounding rectangle of the
    thresholded foreground mass — a standard, lightweight deskew
    technique (`OCR_DESIGN.md` §3's "projection profile angle detection"
    family)."""

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    _, thresholded = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    coordinates = cv2.findNonZero(thresholded)
    if coordinates is None:
        return image

    angle = cv2.minAreaRect(coordinates)[-1]
    # `minAreaRect` returns an angle in (-90, 0]; normalize to the
    # shortest rotation that makes text horizontal.
    if angle < -45:
        angle = 90 + angle
    if abs(angle) < 0.1:
        return image

    height, width = image.shape[:2]
    center = (width // 2, height // 2)
    rotation_matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
    return cv2.warpAffine(
        image,
        rotation_matrix,
        (width, height),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )


def correct_perspective(image: np.ndarray) -> np.ndarray:
    """Detect the document boundary as the largest 4-point contour and
    warp it to a front-on rectangle. No-ops (returns the input unchanged)
    if no suitable quadrilateral is found — a phone photo taken
    front-on has nothing to correct."""

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blurred, 50, 150)
    contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return image

    largest = max(contours, key=cv2.contourArea)
    image_area = image.shape[0] * image.shape[1]
    if cv2.contourArea(largest) < 0.2 * image_area:
        # Too small a boundary candidate relative to the whole image to
        # trust as "this is the document edge" — skip rather than warp
        # against noise.
        return image

    perimeter = cv2.arcLength(largest, True)
    approx = cv2.approxPolyDP(largest, 0.02 * perimeter, True)
    if len(approx) != 4:
        return image

    points = approx.reshape(4, 2).astype(np.float32)
    ordered = _order_quadrilateral_points(points)
    (top_left, top_right, bottom_right, bottom_left) = ordered

    width_a = np.linalg.norm(bottom_right - bottom_left)
    width_b = np.linalg.norm(top_right - top_left)
    target_width = max(int(width_a), int(width_b))

    height_a = np.linalg.norm(top_right - bottom_right)
    height_b = np.linalg.norm(top_left - bottom_left)
    target_height = max(int(height_a), int(height_b))

    if target_width <= 0 or target_height <= 0:
        return image

    destination = np.array(
        [
            [0, 0],
            [target_width - 1, 0],
            [target_width - 1, target_height - 1],
            [0, target_height - 1],
        ],
        dtype=np.float32,
    )
    transform = cv2.getPerspectiveTransform(ordered, destination)
    return cv2.warpPerspective(image, transform, (target_width, target_height))


def _order_quadrilateral_points(points: np.ndarray) -> np.ndarray:
    """Order four corner points as top-left, top-right, bottom-right,
    bottom-left, by sum/difference of coordinates."""

    ordered = np.zeros((4, 2), dtype=np.float32)
    coordinate_sum = points.sum(axis=1)
    ordered[0] = points[np.argmin(coordinate_sum)]
    ordered[2] = points[np.argmax(coordinate_sum)]
    coordinate_diff = np.diff(points, axis=1)
    ordered[1] = points[np.argmin(coordinate_diff)]
    ordered[3] = points[np.argmax(coordinate_diff)]
    return ordered


def denoise(image: np.ndarray) -> np.ndarray:
    return cv2.bilateralFilter(image, d=9, sigmaColor=75, sigmaSpace=75)


def enhance_contrast(image: np.ndarray) -> np.ndarray:
    """CLAHE (`OCR_DESIGN.md` §3) applied to the lightness channel only,
    preserving color relationships for any downstream figure/diagram
    region that isn't pure text."""

    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
    lightness, a_channel, b_channel = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced_lightness = clahe.apply(lightness)
    merged = cv2.merge((enhanced_lightness, a_channel, b_channel))
    return cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)


def preprocess_pipeline(image_bytes: bytes, *, min_resolution_px: int) -> bytes:
    """Run the full preprocessing pipeline in order and return
    re-encoded PNG bytes ready for engine routing."""

    image = decode_image(image_bytes)
    validate_resolution(image, min_px=min_resolution_px)
    image = deskew(image)
    image = correct_perspective(image)
    image = denoise(image)
    image = enhance_contrast(image)
    return encode_image(image)
