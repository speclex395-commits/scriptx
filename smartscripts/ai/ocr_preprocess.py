# ---------------------------------------------------------------
# File: smartscripts/ai/ocr_preprocess.py
# Purpose:
#   Preprocessing utilities for OCR:
#       - RGB conversion
#       - Deskewing
#       - Handwriting preprocessing
#       - Printed/numeric preprocessing
#       - Heuristic numeric detection
# ---------------------------------------------------------------

from PIL import Image, ImageFilter, ImageOps
import numpy as np
import cv2
from typing import Union
import pytesseract
import re

# ============================================================
# GENERAL IMAGE UTILS
# ============================================================

def auto_rotate_upright(pil_img: Image.Image) -> Image.Image:
    """
    Detects text orientation using Tesseract and rotates image upright.
    Handles: 0°, 90°, 180°, 270°.
    """
    try:
        osd = pytesseract.image_to_osd(pil_img)
        rotation = int(re.search(r'Rotate: (\d+)', osd).group(1))
        if rotation != 0:
            return pil_img.rotate(-rotation, expand=True)
    except Exception:
        pass
    return pil_img

def ensure_rgb(img: Union[str, Image.Image, bytes, np.ndarray]) -> Image.Image:
    """
    Load image from various sources, ensure RGB format, and auto-rotate upright.
    """
    if isinstance(img, Image.Image):
        im = img
    elif isinstance(img, (bytes, bytearray)):
        import io
        im = Image.open(io.BytesIO(img))
    elif isinstance(img, np.ndarray):
        if img.ndim == 3:
            im = Image.fromarray(img[..., ::-1])
        else:
            im = Image.fromarray(img)
    else:
        im = Image.open(str(img))
    im = ImageOps.exif_transpose(im)
    im = im.convert("RGB")
    im = auto_rotate_upright(im)
    return im

# ============================================================
# DESKEWING
# ============================================================

def deskew_cv2(pil_img: Image.Image) -> Image.Image:
    """
    Deskew using OpenCV:
      - Convert to grayscale
      - Apply Gaussian blur
      - Compute angle via minAreaRect
      - Rotate image
    """
    arr = np.array(pil_img)
    gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
    blur = cv2.GaussianBlur(gray, (3, 3), 0)
    _, thresh = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    coords = np.column_stack(np.where(thresh > 0))
    if coords.size == 0:
        return pil_img
    angle = cv2.minAreaRect(coords)[-1]
    if angle < -45:
        angle = -(90 + angle)
    else:
        angle = -angle
    if abs(angle) < 0.3:  # negligible
        return pil_img
    (h, w) = gray.shape
    M = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    rotated = cv2.warpAffine(arr, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    return Image.fromarray(rotated).convert("RGB")

# ============================================================
# HANDWRITING PREPROCESSING
# ============================================================

def preprocess_for_handwriting(pil_img: Image.Image, denoise_strength: int = 7) -> Image.Image:
    """
    Minimal processing for handwriting OCR:
      - Deskew
      - Light denoise
      - Mild sharpening
    Avoid binarization (harms TrOCR, Qwen-VL models).
    """
    img = deskew_cv2(pil_img)
    arr = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
    den = cv2.fastNlMeansDenoisingColored(arr, None, denoise_strength, denoise_strength, 7, 21)
    img = Image.fromarray(cv2.cvtColor(den, cv2.COLOR_BGR2RGB))
    # Mild sharpening
    img = img.filter(ImageFilter.UnsharpMask(radius=1, percent=80, threshold=2))
    return img.convert("RGB")

# ============================================================
# PRINTED / NUMERIC PREPROCESSING
# ============================================================

def preprocess_for_printed(pil_img: Image.Image) -> Image.Image:
    """
    Aggressive binarization for printed / numeric OCR (Tesseract, EasyOCR).
    """
    img = deskew_cv2(pil_img)
    arr = np.array(img)
    gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
    gray = cv2.GaussianBlur(gray, (3, 3), 0)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    gray = clahe.apply(gray)
    gray = cv2.normalize(gray, None, 0, 255, cv2.NORM_MINMAX)
    bin_img = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, 
                                    cv2.THRESH_BINARY, 27, 8)
    rgb = cv2.cvtColor(bin_img, cv2.COLOR_GRAY2RGB)
    return Image.fromarray(rgb)

# ============================================================
# HEURISTIC NUMERIC DETECTION
# ============================================================

def is_mostly_numeric(pil_img: Image.Image, pixel_sample: int = 1000, threshold: float = 0.6) -> bool:
    """
    Heuristic: estimate whether an image crop is numeric-like.
    Samples pixels and checks proportion of dark foreground.
    """
    arr = np.array(pil_img.convert("L"))
    _, th = cv2.threshold(arr, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    h, w = th.shape
    xs = np.random.randint(0, h, size=min(pixel_sample, h*w))
    ys = np.random.randint(0, w, size=min(pixel_sample, h*w))
    sample_vals = th[xs, ys]
    fg = (sample_vals == 0).sum()  # black pixels
    return (fg / len(sample_vals)) > threshold
