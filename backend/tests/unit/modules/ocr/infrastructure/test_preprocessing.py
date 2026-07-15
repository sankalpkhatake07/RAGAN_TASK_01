"""Unit tests for the image preprocessing pipeline — real OpenCV, no
external OCR engine involved (CODING_STANDARDS.md §8: infrastructure
adapters with no external service dependency are tested for real)."""

import cv2
import numpy as np
import pytest

from app.modules.ocr.infrastructure.preprocessing import (
    PreprocessingError,
    decode_image,
    deskew,
    encode_image,
    enhance_contrast,
    preprocess_pipeline,
    validate_resolution,
)


def _synthetic_document(width: int = 400, height: int = 300) -> np.ndarray:
    image = np.full((height, width, 3), 255, dtype=np.uint8)
    cv2.putText(
        image, "SAMPLE TEXT 123", (30, height // 2), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 0), 2
    )
    return image


def _encode(image: np.ndarray) -> bytes:
    success, buffer = cv2.imencode(".png", image)
    assert success
    return bytes(buffer)


def test_decode_image_round_trips_a_real_png() -> None:
    original = _synthetic_document()
    decoded = decode_image(_encode(original))
    assert decoded.shape == original.shape


def test_decode_image_raises_on_garbage_bytes() -> None:
    with pytest.raises(PreprocessingError):
        decode_image(b"this is not an image")


def test_encode_image_produces_decodable_png() -> None:
    image = _synthetic_document()
    encoded = encode_image(image)
    redecoded = decode_image(encoded)
    assert redecoded.shape == image.shape


def test_validate_resolution_accepts_large_enough_image() -> None:
    image = _synthetic_document(width=400, height=300)
    validate_resolution(image, min_px=200)  # should not raise


def test_validate_resolution_rejects_too_small_image() -> None:
    image = _synthetic_document(width=50, height=50)
    with pytest.raises(PreprocessingError, match="below the minimum"):
        validate_resolution(image, min_px=200)


def test_deskew_returns_same_shape_for_already_straight_image() -> None:
    image = _synthetic_document()
    result = deskew(image)
    assert result.shape == image.shape


def test_deskew_handles_blank_image_without_raising() -> None:
    blank = np.full((200, 200, 3), 255, dtype=np.uint8)
    result = deskew(blank)
    assert result.shape == blank.shape


def test_enhance_contrast_preserves_shape_and_dtype() -> None:
    image = _synthetic_document()
    result = enhance_contrast(image)
    assert result.shape == image.shape
    assert result.dtype == image.dtype


def test_preprocess_pipeline_end_to_end_returns_valid_png() -> None:
    image = _synthetic_document()
    output_bytes = preprocess_pipeline(_encode(image), min_resolution_px=100)
    result = decode_image(output_bytes)
    assert result.shape[0] > 0
    assert result.shape[1] > 0


def test_preprocess_pipeline_raises_for_undersized_image() -> None:
    tiny = _synthetic_document(width=30, height=30)
    with pytest.raises(PreprocessingError):
        preprocess_pipeline(_encode(tiny), min_resolution_px=200)
