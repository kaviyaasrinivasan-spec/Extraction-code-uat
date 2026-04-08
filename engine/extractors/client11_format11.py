# engine/extractors/client1_format1.py
# -------------------------------------------------------------
# Client 1 - Format 1 OCR Extractor (Two-Pass Architecture)
# PASS 1: Tesseract @ DPI 300 for ALL fields EXCEPT Delivery Address
# PASS 2: Calls delivery_address.extract_delivery_address_v2() with PaddleOCR
# Returns complete RAW dict with all fields
# -------------------------------------------------------------

import os
import re
import json
import shutil
import logging
import platform
import mimetypes
from datetime import datetime
from collections import defaultdict
from difflib import get_close_matches
from typing import Dict, Any, Tuple, Optional, List

# Google Document AI Imports
from google.api_core.client_options import ClientOptions
from google.cloud import documentai

import pytesseract
from pdf2image import convert_from_path
from pytesseract import Output
from PIL import Image, ImageOps, ImageFilter
import cv2  # Added for deskewing
import numpy as np # Added for matrix operations
from difflib import SequenceMatcher # Added for fuzzy matching

# Try enabling HEIC support for PIL
try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

# Disable PIL decompression bomb limit to allow large camera-captured images
Image.MAX_IMAGE_PIXELS = None

# Import the dedicated delivery address extractor (second pass)
# We'll try to import the structured API if available, otherwise fall back to v2
_HAS_DELIVERY_EXTRACTOR = False
_extract_delivery_struct = None
_extract_delivery_v2 = None
try:
    from engine.extractors.delivery_address import extract_delivery_address_struct, extract_delivery_address_v2
    _HAS_DELIVERY_EXTRACTOR = True
    _extract_delivery_struct = extract_delivery_address_struct
    _extract_delivery_v2 = extract_delivery_address_v2
except Exception as e:
    try:
        from engine.extractors.delivery_address import extract_delivery_address_v2
        _HAS_DELIVERY_EXTRACTOR = True
        _extract_delivery_v2 = extract_delivery_address_v2
    except Exception:
        _HAS_DELIVERY_EXTRACTOR = False
        print(f"Warning: delivery_address module not available: {e}")

# Optional AI-assisted refinement for specific fields
_HAS_AI_REFINER = False
_refine_consignee = None
try:
    from engine.extractors.ai_refine_all_fields import refine_consignee
    _HAS_AI_REFINER = True
    _refine_consignee = refine_consignee
except Exception:
    _HAS_AI_REFINER = False
    _refine_consignee = None

# Optional salvage helper for low-alpha / code-heavy lines
_salvage_consignee = None
try:
    from engine.extractors.consignee import salvage_consignee
    _salvage_consignee = salvage_consignee
except Exception:
    _salvage_consignee = None

# -------------------------
# Logging
# -------------------------
logger = logging.getLogger(__name__)
if not logger.handlers:
    h = logging.StreamHandler()
    h.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))
    logger.addHandler(h)
# Set to DEBUG for more detailed extraction logging, INFO for normal operation
logger.setLevel(logging.DEBUG if os.getenv("EXTRACTOR_DEBUG") else logging.INFO)

# -------------------------
# Where to save crop images (Windows absolute path as requested)
# -------------------------
CROPS_FOLDER = os.path.join(os.getcwd(), "crop")


# -------------------------
# Google Document AI Configuration
# -------------------------
# Hardcoding credentials as requested for integration
PROJECT_ID = "silken-obelisk-468109-i6"
LOCATION = "us"  # Format is 'us' or 'eu'
PROCESSOR_ID = "91a3ccbac8c501f8" # From user screenshot
CREDENTIALS_PATH = os.path.join(os.path.dirname(__file__), "..", "silken-obelisk-468109-i6-6cd0801ab952.json")
