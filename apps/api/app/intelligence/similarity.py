"""Deterministic text and image similarity (v0.7).

Text similarity is token Jaccard similarity on normalized titles.
Image similarity is a perceptual hash: each image is reduced to an
8 by 8 grayscale average hash (64 bits) with Pillow, and two images
are similar when their Hamming distance is 10 or less. This is a
perceptual hash, not AI image understanding. Images that cannot be
decoded get no hash and are recorded as unhashable.
"""

import hashlib
import io
import re

from .identification import normalize_gtin

IMAGE_SIMILARITY_MAX_DISTANCE = 10
TEXT_DUPLICATE_THRESHOLD = 0.85
TEXT_MATCH_THRESHOLD = 0.6


def tokenize(text: str | None) -> set[str]:
    if not text:
        return set()
    cleaned = re.sub(r"[^a-z0-9 ]+", " ", text.lower())
    return {token for token in cleaned.split() if token}


def text_similarity(left: str | None, right: str | None) -> float:
    """Jaccard similarity of the token sets, 0.0 to 1.0."""
    left_tokens = tokenize(left)
    right_tokens = tokenize(right)
    if not left_tokens or not right_tokens:
        return 0.0
    shared = len(left_tokens & right_tokens)
    total = len(left_tokens | right_tokens)
    return shared / total if total else 0.0


def average_hash(image_bytes: bytes) -> str | None:
    """Return the 16 hex character average hash of an image, or None.

    The image is converted to grayscale, resized to 8 by 8, and each
    pixel is compared with the mean pixel value. Images Pillow cannot
    decode return None.
    """
    try:
        from PIL import Image
    except ImportError:
        return None
    try:
        with Image.open(io.BytesIO(image_bytes)) as image:
            gray = image.convert("L").resize((8, 8))
            pixels = list(gray.getdata())
    except Exception:
        return None
    mean = sum(pixels) / len(pixels)
    bits = 0
    for pixel in pixels:
        bits = (bits << 1) | (1 if pixel >= mean else 0)
    return format(bits, "016x")


def content_hash(image_bytes: bytes) -> str:
    return hashlib.sha256(image_bytes).hexdigest()


def hamming_distance(left_hash: str, right_hash: str) -> int:
    """Hamming distance between two 16 hex character hashes."""
    try:
        left = int(left_hash, 16)
        right = int(right_hash, 16)
    except ValueError:
        return 64
    return bin(left ^ right).count("1")


def image_similarity(left_hash: str | None, right_hash: str | None) -> float | None:
    """Similarity 0.0 to 1.0 from two average hashes, or None.

    Returns None when either hash is missing. A distance of 0 is
    1.0, a distance of 10 is 0.5, and anything above 10 is 0.0.
    """
    if not left_hash or not right_hash:
        return None
    distance = hamming_distance(left_hash, right_hash)
    if distance > IMAGE_SIMILARITY_MAX_DISTANCE:
        return 0.0
    return round(1.0 - (distance / (IMAGE_SIMILARITY_MAX_DISTANCE * 2)), 4)


def gtin_matches(left: str | None, right: str | None) -> bool:
    left_clean = normalize_gtin(left)
    right_clean = normalize_gtin(right)
    return bool(left_clean and right_clean and left_clean == right_clean)
