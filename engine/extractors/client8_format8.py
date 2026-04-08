# engine/extractors/client8_format8.py
# -------------------------------------------------------------
# Client 8 - Format 8 OCR Extractor (SANKAGIRI Branch)
# Ported from Client 4 Format 4 with SANKAGIRI specific fixes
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
# Path Configuration (Dynamic)
# -------------------------
# Get the directory of the current script
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
# Get the project engine directory
ENGINE_DIR = os.path.dirname(SCRIPT_DIR)

# Where to save crop images
CROPS_FOLDER = os.path.join(ENGINE_DIR, "crop")
os.makedirs(CROPS_FOLDER, exist_ok=True)

# -------------------------
# Google Document AI Configuration
# -------------------------
# Hardcoding credentials as requested for integration
PROJECT_ID = "silken-obelisk-468109-i6"
LOCATION = "us"  # Format is 'us' or 'eu'
PROCESSOR_ID = "91a3ccbac8c501f8" # From user screenshot
CREDENTIALS_PATH = os.path.join(ENGINE_DIR, "silken-obelisk-468109-i6-6cd0801ab952.json")

def get_docai_client():
    """Returns an authenticated Document AI client."""
    if not os.path.exists(CREDENTIALS_PATH):
        raise FileNotFoundError(f"Service account key not found at: {CREDENTIALS_PATH}")
    
    # Set the credentials environment variable explicitly for this process
    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = CREDENTIALS_PATH
    
    opts = ClientOptions(api_endpoint=f"{LOCATION}-documentai.googleapis.com")
    client = documentai.DocumentProcessorServiceClient(client_options=opts)
    return client

def process_document_docai(file_path: str, mime_type: str = "application/pdf") -> str:
    """
    Process a document (PDF or Image) using Google Document AI and return the full text.
    """
    try:
        client = get_docai_client()
        name = client.processor_path(PROJECT_ID, LOCATION, PROCESSOR_ID)

        # Read the file into memory
        with open(file_path, "rb") as image:
            image_content = image.read()

        # Load Binary Data into Document AI RawDocument Object
        raw_document = documentai.RawDocument(
            content=image_content, 
            mime_type=mime_type
        )

        # Configure the process request
        request = documentai.ProcessRequest(
            name=name,
            raw_document=raw_document
        )

        logger.info(f"Sending document to Google DocAI (Processor: {PROCESSOR_ID})...")
        result = client.process_document(request=request)
        document = result.document
        
        logger.info(f"Google DocAI Success! Extracted {len(document.text)} chars.")
        return document.text

    except Exception as e:
        logger.error(f"Google Document AI Failed: {e}")
        # Falling back to Tesseract is handled in run() or by returning empty string
        # for caller to handle. For now, raising to alert process.
        if "401" in str(e) or "Unauthorized" in str(e):
             # Specific error that we know how to handle via fallback
             logger.warning("Auth error detected. Returning empty string to trigger Tesseract fallback.")
             return ""
        raise RuntimeError(f"Google DocAI Error: {e}")

# -------------------------
# Tesseract / Poppler detection helpers
# -------------------------
def _detect_tesseract(explicit_cmd: Optional[str] = None) -> str:
    """Detect Tesseract executable across platforms"""
    if explicit_cmd and os.path.exists(explicit_cmd):
        pytesseract.pytesseract.tesseract_cmd = explicit_cmd
        return explicit_cmd

    env_cmd = os.getenv("TESSERACT_CMD")
    if env_cmd and os.path.exists(env_cmd):
        pytesseract.pytesseract.tesseract_cmd = env_cmd
        return env_cmd

    found = shutil.which("tesseract")
    if found:
        pytesseract.pytesseract.tesseract_cmd = found
        return found

    system = platform.system()
    if system == "Windows":
        cands = [
            r"C:\\Program Files\\Tesseract-OCR\\tesseract.exe",
            r"C:\\Tesseract-OCR\\tesseract.exe",
        ]
    elif system == "Darwin":
        cands = ["/opt/homebrew/bin/tesseract", "/usr/local/bin/tesseract", "/opt/local/bin/tesseract"]
    else:
        cands = ["/usr/bin/tesseract", "/usr/local/bin/tesseract"]

    for c in cands:
        if os.path.exists(c):
            pytesseract.pytesseract.tesseract_cmd = c
            return c

    logger.warning("Tesseract not found. Install it or set TESSERACT_CMD environment variable.")
    return ""

def _detect_poppler(explicit_path: Optional[str] = None) -> Optional[str]:
    """Detect Poppler path (Windows only)"""
    if platform.system() != "Windows":
        return None
    
    if explicit_path and os.path.isdir(explicit_path):
        return explicit_path
    
    env_p = os.getenv("POPPLER_PATH")
    if env_p and os.path.isdir(env_p):
        return env_p
    
    guesses = [
        r"C:\poppler-25.07.0\Library\bin",
        r"C:\Users\Public\poppler\bin",
        r"C:\poppler\bin",
    ]
    for g in guesses:
        if os.path.isdir(g):
            return g
    
    return None

# -------------------------
# OCR Preprocessing Helpers
# -------------------------
def _rotate_upright(img: Image.Image) -> Image.Image:
    """Detect and correct image rotation using Tesseract OSD"""
    try:
        osd = pytesseract.image_to_osd(img)
        for ln in osd.splitlines():
            if "Rotate:" in ln:
                deg = int(ln.split(":")[1].strip())
                if deg != 0:
                    return img.rotate(360 - deg, expand=True)
                break
    except Exception:
        pass
    return img

def _preprocess_variants_fast(img: Image.Image) -> List[Image.Image]:
    """Create preprocessed image variants for better OCR"""
    img = _rotate_upright(img)
    
    # Upscale image for better character recognition
    width, height = img.size
    img = img.resize((int(width * 1.5), int(height * 1.5)), Image.Resampling.LANCZOS)
    
    # Variant 1: Autocontrast grayscale
    g = ImageOps.autocontrast(img.convert("L"))
    
    # Variant 2: Sharpened version
    sharp = g.filter(ImageFilter.UnsharpMask(radius=1.4, percent=140, threshold=3))
    
    # Variant 3: Enhanced contrast and noise reduction
    enhanced = g.copy()
    try:
        import cv2
        import numpy as np
        cv_img = np.array(enhanced)
        thresh = cv2.adaptiveThreshold(cv_img, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 15, 2)
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, 1))
        morph = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel)
        enhanced = Image.fromarray(morph)
    except ImportError:
        enhanced = ImageOps.autocontrast(enhanced)
        enhanced = enhanced.filter(ImageFilter.MedianFilter(size=3))
    
    return [g, sharp, enhanced]

def _ocr_configs_fast(img: Image.Image) -> List[str]:
    """Run multiple Tesseract configs and return text results"""
    cfgs = [
        r"--oem 1 --psm 6 -c preserve_interword_spaces=1",
        r"--oem 1 --psm 4 -c preserve_interword_spaces=1",
        r"--oem 1 --psm 3 -c preserve_interword_spaces=1",
        r"--oem 1 --psm 11",
    ]
    outs: List[str] = []
    for cfg in cfgs:
        try:
            txt = pytesseract.image_to_string(img, config=cfg, lang="eng") or ""
            if txt.strip():
                outs.append(txt)
        except Exception:
            continue
    return outs

def _merge_text(blocks: List[str]) -> str:
    """Merge text blocks, removing duplicates while preserving order"""
    seen = set()
    merged = []
    for block in blocks:
        for ln in (block or "").splitlines():
            s = (ln or "").rstrip()
            if not s:
                continue
            key = s.strip()
            if key in seen:
                continue
            seen.add(key)
            merged.append(s)
    return "\n".join(merged)

# -------------------------
# Delivery Address Helpers (Google Document AI Version)
# -------------------------

def extract_delivery_address_docai(full_text: str) -> Optional[str]:
    """
    Extract Delivery Address from Google Document AI text.
    Modified for SANKAGIRI to be more resilient.
    """
    if not full_text:
        return None
        
    # 1. Find START marker - SANKAGIRI Optimized
    # Avoid early triggers on "Consignee" headers at the top of the page
    start_match = re.search(r'(?:Name\s*&\s*Address\s*of\s*Recipient|Ship\s*to|Delivery\s*Address)[^\n]*', full_text, re.IGNORECASE)
    
    if not start_match:
        # Fallback to loose search but check specifically for the one followed by address lines
        start_match = re.search(r'(?:Recipient|Consignee|Ship\s*to)[^\n]*', full_text, re.IGNORECASE)
    
    if not start_match:
        logger.warning("[Delivery DocAI] Start marker not found.")
        return None
        
    start_pos = start_match.end()
    remaining_text = full_text[start_pos:]
    
    # 2. Extract lines until STOP marker
    lines = []
    for line in remaining_text.splitlines():
        line = line.strip()
        if not line:
            continue
            
        # Check for STOP markers
        if re.match(r'^(State|State\s*Code|Phone|Mob|Email|Ph\.|Ph\s*:)', line, re.IGNORECASE):
            break
            
        # Check for "Description of Goods" (sometimes appears below)
        # SANKAGIRI: Only stop if we already have some lines, to avoid skipping valid Address sections
        if len(lines) > 2 and re.match(r'^(Description\s*of|HSN\s*Code|S\.\s*No|Particulars)', line, re.IGNORECASE):
            break
        
        # SKIP markers: Headers or labeled fields inside address block
        if re.search(r'(Recipient\s*PO|Recipient\s*Code)', line, re.IGNORECASE):
            continue
            
        # SKIP orphaned date values or numeric strings that aren't pincodes
        is_date = re.search(r'\d{1,4}[./-]\d{1,2}[./-]\d{2,4}', line)
        is_pincode = re.fullmatch(r'\d{6}|\d{3}\s\d{3}', line.strip())
        
        has_alpha = re.search(r'[A-Za-z]', line)
        
        if is_date or (not has_alpha and not is_pincode):
             continue

        lines.append(line)
        if len(lines) > 12:
            break
            
    # 3. Clean and Join
    if not lines:
        return None
        
    # Remove metadata lines stuck at beginning
    noise_patterns = [r'^HSN', r'^Commodity', r'Cement', r'^Driver', r'^IRN', r'^Whether', r'^Name\s*&\s*Address', r'^Recipient']
    while lines and any(re.search(p, lines[0], re.IGNORECASE) for p in noise_patterns):
         lines.pop(0)

    # Re-clean stray Consignee/Recipient labels
    if lines:
        lines = [l for l in lines if not re.match(r'^(Recipient|Consignee|Ship\s*To)$', l, re.IGNORECASE)]

    address_block = ", ".join(lines)
    logger.info(f"[Delivery DocAI] Extracted: {address_block}")
    return address_block

def extract_delivery_address_state(full_text: str, delivery_address: Optional[str] = None, destination: Optional[str] = None) -> Optional[str]:
    """
    Extract Delivery Address State strictly.
    Modified for SANKAGIRI: City mapping and prioritized searching.
    """
    if not full_text and not delivery_address:
        return None
        
    STATE_MAP = {
        "TN": "TAMIL NADU",
        "AP": "ANDHRA PRADESH",
        "KA": "KARNATAKA",
        "KL": "KERALA",
        "TS": "TELANGANA",
        "TG": "TELANGANA"
    }

    INDIAN_STATES = [
        "ANDHRA PRADESH", "ARUNACHAL PRADESH", "ASSAM", "BIHAR", "CHHATTISGARH", 
        "GOA", "GUJARAT", "HARYANA", "HIMACHAL PRADESH", "JHARKHAND", "KARNATAKA", 
        "KERALA", "MADHYA PRADESH", "MAHARASHTRA", "MANIPUR", "MEGHALAYA", "MIZORAM", 
        "NAGALAND", "ODISHA", "PUNJAB", "RAJASTHAN", "SIKKIM", "TAMIL NADU", 
        "TELANGANA", "TRIPURA", "UTTAR PRADESH", "UTTARAKHAND", "WEST BENGAL",
        "TAMILNADU", "PUDUCHERRY", "DELHI"
    ]

    # Specific city-to-state mapping for SANKAGIRI branch destinations
    CITY_STATE_MAP = {
        "KOLLEGAL": "KARNATAKA",
        "CHAMARAJANAGAR": "KARNATAKA",
        "BANGALORE": "KARNATAKA",
        "BENGALURU": "KARNATAKA",
        "MYSORE": "KARNATAKA",
        "MYSURU": "KARNATAKA",
        "HOSUR": "TAMIL NADU",
        "SALEM": "TAMIL NADU",
        "SANKAGIRI": "TAMIL NADU",
        "COIMBATORE": "TAMIL NADU",
        "ERODE": "TAMIL NADU"
    }

    # 1. Check within Destination name for known cities
    if destination:
        dest_upper = destination.upper()
        for city, state in CITY_STATE_MAP.items():
            if city in dest_upper:
                logger.debug(f"[State Extractor] Matched city '{city}' in Destination -> {state}")
                return state

    # 2. Check within delivery_address if provided
    if delivery_address:
        addr_upper = delivery_address.upper()
        # Check full state names first
        for s in INDIAN_STATES:
            if s in addr_upper:
                logger.debug(f"[State Extractor] Matched state '{s}' in Address Block.")
                return s
        # Check known cities within address
        for city, state in CITY_STATE_MAP.items():
            if city in addr_upper:
                logger.debug(f"[State Extractor] Matched city '{city}' in Address Block -> {state}")
                return state
        # Check abbreviations (stricter regex to avoid "EXTN" suffix)
        for abbr, full_name in STATE_MAP.items():
            if re.search(r'\b' + re.escape(abbr) + r'\b', addr_upper):
                logger.debug(f"[State Extractor] Matched abbreviation '{abbr}' in Address Block -> {full_name}")
                return full_name

    # Pre-clean for common OCR label artifacts
    clean_text = re.sub(r'S\s*t\s*a\s*t\s*e\s*:', 'State:', full_text, flags=re.IGNORECASE)

    # 1. Target the Delivery block first - SANKAGIRI specific search area
    delivery_match = re.search(r'(?:Delivery\s*Address|Address\s*of\s*Delivery|Recipient|Consignee|Ship\s*to|Sold\s*to)', clean_text, re.IGNORECASE)
    # Strict 1500 char search area to prevent hallucinations
    search_area = clean_text[delivery_match.end():delivery_match.end()+1500] if delivery_match else clean_text

    # 2. Flexible patterns
    patterns = [
        r'State\s*[:\-]\s*(.*?)(?:\n\n|\s{3,}|State\s*Code|GST|$)',
        r'Place\s*of\s*Supply\s*[:\-]\s*(.*?)(?:\n\n|\s{3,}|$)',
        r'State\s+\d{1,2}\s*[:\-]?\s*(.*?)(?:\n\n|\s{3,}|$)'
    ]
    
    for pattern in patterns:
        matches = re.finditer(pattern, search_area, re.IGNORECASE | re.DOTALL)
        for match in matches:
            candidate = match.group(1).strip()
            candidate_single_line = re.sub(r'\s+', ' ', candidate).upper()
            
            # Check abbreviations
            words = candidate_single_line.split()
            for w in words:
                if w in STATE_MAP:
                    return STATE_MAP[w]
            
            # Check full names
            for s in INDIAN_STATES:
                if s in candidate_single_line:
                    return s
                    
    # Final fallback within search area: check if any state appears in the address lines
    for s in INDIAN_STATES:
        if re.search(r'\b' + re.escape(s) + r'\b', search_area, re.IGNORECASE):
            return s
    
    return None

def clean_trailing_noise(text):
    """Strip noise and unwanted artifacts from the end of the extracted name."""
    if not text:
        return text
    text = text.strip()
    text = re.sub(r'[^a-zA-Z0-9)\]]+$', '', text).strip()
    if len(text) > 3:
        text = re.sub(r'\s+[a-z0-9]$', '', text).strip()
        text = re.sub(r'\s+[xX]$', '', text).strip()
    return text.strip()

def get_header_points(image_cv):
    """Find multiple points along the 'Name & Address of Delivery' header to detect curvature."""
    data = pytesseract.image_to_data(image_cv, config='--psm 6', output_type=pytesseract.Output.DICT)
    points = []
    for i in range(len(data['text'])):
        text = data['text'][i].lower().strip()
        if not text: continue
        if any(k in text for k in ['name', 'addr', 'deliv', 'recip', 'consign']):
            if data['conf'][i] > 25:
                points.append({
                    'x': data['left'][i] + data['width'][i] // 2,
                    'y': data['top'][i] + data['height'][i] // 2,
                    'left': data['left'][i],
                    'right': data['left'][i] + data['width'][i],
                    'conf': data['conf'][i]
                })
    if not points: return None
    avg_y = np.median([p['y'] for p in points])
    line_points = [p for p in points if abs(p['y'] - avg_y) < 25]
    if not line_points: return None
    return sorted(line_points, key=lambda p: p['x'])

def piecewise_deskew(image, points, target_y=20, crop_height=125):
    """Straighten the image based on a set of control points along a curve."""
    if not points: return image
    (h, w) = image.shape[:2]
    map_x = np.zeros((crop_height, w), np.float32)
    map_y = np.zeros((crop_height, w), np.float32)
    if len(points) < 2:
        local_y = points[0]['y']
        for cy in range(crop_height):
            for x in range(w):
                map_x[cy, x] = x
                map_y[cy, x] = local_y + (cy - target_y)
    else:
        xs = [p['x'] for p in points]
        ys = [p['y'] for p in points]
        for x in range(w):
            if x <= xs[0]: local_y = ys[0]
            elif x >= xs[-1]: local_y = ys[-1]
            else:
                for i in range(len(xs)-1):
                    if xs[i] <= x <= xs[i+1]:
                        ratio = (x - xs[i]) / (xs[i+1] - xs[i])
                        local_y = ys[i] + ratio * (ys[i+1] - ys[i])
                        break
            for cy in range(crop_height):
                map_x[cy, x] = x
                map_y[cy, x] = local_y + (cy - target_y)
    return cv2.remap(image, map_x, map_y, interpolation=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)

def is_stop_line(text):
    """Check if a line marks the end of the address block."""
    text_upper = text.upper().strip()
    stop_starts = ["PHONE", "STATE", "MOB", "EMAIL", "PH:", "PH :", "TIN", "GST"]
    for s in stop_starts:
        if text_upper.startswith(s): return True
    if "STATE CODE" in text_upper: return True
    return False

def clean_address_lines_robust(lines):
    """Clean up the extracted address text, respecting stop markers."""
    final_lines = []
    for line in lines:
        l = line.strip()
        if not l: continue
        if is_stop_line(l): break
        l = re.sub(r'\s*[;|!\\/]+$', '', l).strip()
        if l: final_lines.append(l)
    return ", ".join(final_lines)

def extract_delivery_address_robust(page_image, page_num=0, debug=False) -> str:
    """
    Extract Delivery Address using Bend-Crop (piecewise deskewing).
    Modified for SANKAGIRI to handle various headers.
    """
    try:
        img_cv = cv2.cvtColor(np.array(page_image), cv2.COLOR_RGB2BGR)
        height, width = img_cv.shape[:2]
        
        search_y1, search_y2 = int(height * 0.10), int(height * 0.60)
        search_x1, search_x2 = int(width * 0.40), int(width * 0.98)
        search_area = img_cv[search_y1:search_y2, search_x1:search_x2]
        
        header_points = get_header_points(search_area)
        if header_points:
            hw = header_points[-1]['right'] - header_points[0]['left']
            hx_start = header_points[0]['left']
            straightened = piecewise_deskew(search_area, header_points, target_y=20, crop_height=600)
            
            gray_straight = cv2.cvtColor(straightened, cv2.COLOR_BGR2GRAY)
            bw = cv2.adaptiveThreshold(~gray_straight, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY, 15, -2)
            
            vertical = bw.copy()
            v_len = straightened.shape[0] // 15
            verticalStructure = cv2.getStructuringElement(cv2.MORPH_RECT, (1, v_len))
            vertical = cv2.erode(vertical, verticalStructure)
            vertical = cv2.dilate(vertical, verticalStructure)
            
            cnts, _ = cv2.findContours(vertical, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            hx_start = header_points[0]['left']
            hx_end = header_points[-1]['right']
            best_x_left = -1
            min_dist_left = float('inf')
            best_x_right = -1
            
            for c in cnts:
                x, y, w, h = cv2.boundingRect(c)
                cx = x + w // 2
                if h < 150: continue 
                if cx < hx_start:
                    dist = hx_start - cx
                    if dist < min_dist_left and dist < (hw * 0.45):
                        min_dist_left = dist
                        best_x_left = x + w
                elif cx > hx_end:
                    if cx > best_x_right:
                        best_x_right = cx

            crop_y1 = 45 
            crop_y2_initial = 580 
            if best_x_left != -1:
                crop_x1 = best_x_left + 2 
            else:
                crop_x1 = max(0, hx_start - int(hw * 0.20)) 
                
            if best_x_right != -1:
                crop_x2 = best_x_right - 2
            else:
                crop_x2 = straightened.shape[1]
            
            probe_crop = straightened[crop_y1:crop_y2_initial, crop_x1:crop_x2]
            if probe_crop.size == 0: return ""
                
            gray = cv2.cvtColor(probe_crop, cv2.COLOR_BGR2GRAY)
            _, thresh = cv2.threshold(gray, 150, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            data = pytesseract.image_to_data(thresh, config='--psm 6', output_type=pytesseract.Output.DICT)
            
            cut_y = probe_crop.shape[0] 
            stop_found = False
            for i in range(len(data['text'])):
                word = data['text'][i].strip().lower()
                if not word: continue
                clean_word = re.sub(r'[^\w]', '', word)
                if clean_word in ['phone', 'state', 'mob', 'email', 'ph', 'mobile', 'gstin', 'gst']:
                    t = int(data['top'][i])
                    if t < cut_y:
                        cut_y = t
                        stop_found = True
            
            if stop_found: cut_y = max(0, cut_y - 5)
            final_crop = probe_crop[0:cut_y, :]
            
            final_gray = cv2.cvtColor(final_crop, cv2.COLOR_BGR2GRAY)
            _, final_thresh = cv2.threshold(final_gray, 150, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            text = pytesseract.image_to_string(final_thresh, config='--psm 6').strip()
            lines = [l.strip() for l in text.split('\n') if l.strip()]
            
            if lines:
                cleaned = clean_address_lines_robust(lines)
                logger.info(f"[Delivery] Extracted Robust: {cleaned}")
                return cleaned
    except Exception as e:
        logger.error(f"[Delivery] Robust extraction failed: {e}")
    return ""

# -------------------------
# Date Normalization & Parsing
# -------------------------
def normalize_for_dates(s: str) -> str:
    """Normalize OCR artifacts in date strings"""
    trans = str.maketrans({'O': '0', 'o': '0', 'I': '1', 'l': '1', '|': '1', 'S': '5', 's': '5', 'B': '8'})
    return s.translate(trans)

def _normalize_ocr_smudge(text: str) -> str:
    """Normalize smudged OCR characters to most likely values."""
    if not text: return text
    ocr_fixes = {'O': '0', 'o': '0', 'I': '1', 'l': '1', 'L': '1', '|': '1', 'S': '5', 's': '5', 'Z': '2', 'z': '2', 'B': '8', 'g': '9', 'q': '9', 'D': '0', 'i': '1'}
    return "".join(ocr_fixes.get(c, c) for c in text)

def try_parse_date(s: str):
    """Try parsing date string with multiple formats"""
    if not s: return None
    s = _normalize_ocr_smudge(s.strip())
    s = re.sub(r'\s*([./-])\s*', r'\1', s)
    for fmt in ["%d.%m.%Y", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%y", "%d-%m-%y", "%d/%m/%y"]:
        try: return datetime.strptime(s, fmt)
        except Exception: continue
    return None

def extract_invoice_date(full_text: str, invoice_no: str = None) -> Optional[str]:
    """Extract invoice date"""
    norm = normalize_for_dates(full_text)
    pat = re.compile(r'([0-3O]?[0-9OIlSs][./-][01O]?[0-9OIlSs][./-][0-9OIlSs]{2,4})')
    for line in norm.splitlines():
        if re.search(r'\b(date|invoice|d\.?[o0]\.?|d\.?[o0]\.?no)\b', line, re.IGNORECASE):
            m = pat.search(line)
            if m:
                dt = try_parse_date(m.group(1))
                if dt: return dt.strftime("%d.%m.%Y")
    for m in pat.finditer(norm):
        dt = try_parse_date(m.group(1))
        if dt: return dt.strftime("%d.%m.%Y")
    return None

def find_value(pattern: str, text: str, flags=re.IGNORECASE | re.DOTALL) -> Optional[str]:
    """Generic regex value extractor"""
    m = re.search(pattern, text, flags)
    return m.group(1).strip() if m else None

# -------------------------
# Field Extractors (PASS 1)
# -------------------------

def extract_invoice_no(text: str) -> Optional[str]:
    """Extract invoice/D.I. number - Ported from Client 4 Format 4 with SANKAGIRI optimizations"""
    if not text:
        return None
        
    U = text.upper()
    
    def keep_digits(s: str) -> Optional[str]:
        if not s:
            return None
        # Normalize OCR errors before extracting digits
        normalized = _normalize_ocr_smudge(s)
        
        # SANKAGIRI Optimization: Prioritize 10-digit numbers starting with 8
        all_nums = re.findall(r'[0-9OIlSs]+', normalized)
        for n_raw in all_nums:
            n = re.sub(r'[^0-9]', '', _normalize_ocr_smudge(n_raw))
            if len(n) == 10 and n.startswith('8'):
                return n
                
        nums = re.findall(r'\d{6,}', normalized)
        if not nums:
            nums = re.findall(r'(?:\d\s+){5,}\d', normalized)
            if nums:
                return re.sub(r'\s+', '', nums[0])
            return None
        nums.sort(key=len, reverse=True)
        return nums[0]

    # Flexible patterns allowing OCR errors in numbers (from Client 4)
    patterns = [
        r'D[.\s]*[I1L][.\s]*(?:[IL1][.\s]*)?N[O0][.\s]*(?:&\s*DATE)?[:\-\s]*([0-9OIlSs\s]{6,})',
        r'\bD[.\s]*I[.\s]*N[O0][.\s]*[:\-\s]*([0-9OIlSs\s]{6,})',
        r'\bINV(?:OICE)?\s*NO[.\s:]*([A-Z0-9OIlSs\-/\s]{6,})',
        r'Invoice\s*No[^0-9OIlSs]*([0-9OIlSs]{5,})',
    ]
    
    for pat in patterns:
        m = re.search(pat, U, re.IGNORECASE | re.DOTALL)
        if m:
            val = keep_digits(m.group(1))
            if val:
                return val

    # Backup pattern (from Client 4)
    m = re.search(r'D[.\s]*[I1L][.\s]*(?:[IL1][.\s]*)?N[O0].{0,30}?([0-9OIlSs]{6,})', U, re.IGNORECASE | re.DOTALL)
    if m:
        extracted = m.group(1)
        normalized = _normalize_ocr_smudge(extracted)
        cleaned = re.sub(r'[^0-9]', '', normalized)
        if len(cleaned) >= 6:
            return cleaned
            
    # SANKAGIRI Fallback: Any 10-digit number starting with 8
    all_8_nums = re.findall(r'\b8[0-9]{9}\b', re.sub(r'[^0-9\s]', '', _normalize_ocr_smudge(text)))
    if all_8_nums:
        return all_8_nums[0]
    
    return None

def extract_lr(text: str) -> Optional[str]:
    """Extract L.R./RR number"""
    patterns = [
        (r'L\.R\.No/RR\s*No\.?\s*:\s*([0-9OIlSs]{2,7})', re.IGNORECASE),
        (r'L\.?R\.?\s*No\.?/RR\s*No\.?\s*:\s*([0-9OIlSs]{2,7})', re.IGNORECASE),
        (r'L\.?R\.?\s*No\.?\s*/?\s*RR\s*No?.*?[:.\s/\\-]*([0-9OIlSs]{2,7})', re.IGNORECASE),
    ]
    found_matches = []
    for i, (pattern, flags) in enumerate(patterns):
        matches = re.finditer(pattern, text, flags)
        for m in matches:
            extracted = m.group(1)
            normalized = _normalize_ocr_smudge(extracted)
            cleaned = re.sub(r'[^0-9]', '', normalized)
            if 2 <= len(cleaned) <= 7:
                if len(cleaned) == 4 and cleaned[:2] in ['19', '20']: continue
                found_matches.append((cleaned, m.start(), i+1))
    if found_matches:
        found_matches.sort(key=lambda x: (x[2], x[1]))
        return found_matches[0][0]
    return None

def extract_irn(text: str) -> Optional[str]:
    """Extract IRN"""
    m = re.search(r'IRN[:.\\s]*([a-zA-Z0-9OIlSs]+)', text, re.IGNORECASE | re.DOTALL)
    if m: return _normalize_ocr_smudge(m.group(1).strip())
    return None

def extract_rate(text: str) -> Optional[str]:
    """Extract Rate per MT - Robust for SANKAGIRI"""
    if not text: return None
    U = text.upper().replace('O', '0').replace('I', '1').replace('L', '1')
    
    # 1. Look for Rate per MT specifically
    m = re.search(r'RATE\s*(?:PER)?\s*MT\s*[:\-]?\s*([0-9,.\s]{4,15})', U)
    if m:
        num = re.sub(r'[^0-9.]', '', m.group(1))
        if num and '.' in num: return num
        
    # 2. Look for numbers like 4123.00 followed by MT
    m2 = re.search(r'([0-9]{1,3}\s*,?\s*[0-9]{2,}\s*\.[0-9]{2})\s*MT', text, re.IGNORECASE)
    if m2:
        return re.sub(r'[^0-9.]', '', m2.group(1))
        
    # 3. General rate pattern after "Rate" anywhere
    m_rate = re.search(r'Rate[:\-]?\s*([0-9,.]{3,})', text, re.IGNORECASE)
    if m_rate:
        return re.sub(r'[^0-9.]', '', m_rate.group(1))
    return None

def extract_driver_mobile(text: str) -> Optional[str]:
    """Extract mobile number"""
    m = re.search(r'\b([6-9][0-9OIlSs]{9})\b', text, re.MULTILINE)
    if m:
        cleaned = re.sub(r'[^0-9]', '', _normalize_ocr_smudge(m.group(1)))
        if len(cleaned) == 10 and cleaned[0] in '6789': return cleaned
    return None

def extract_consignee(text: str) -> Optional[str]:
    """Extract consignee company name"""
    header_re = re.compile(r'(?:Name\s*(?:&|and)\s*Address\s*(?:of|0f|o1|01|:)?\s*(?:Recipient|Consignee))\s*:?', re.IGNORECASE)
    stop_tokens = re.compile(r'\b(?:GSTIN|GST|STATE|PLACE\s+OF\s+SUPPLY|PO\s*NO(?:/DATE)?|DATE|EMAIL|MOBILE|PHONE|PAN)\b', re.IGNORECASE)
    suffix_pat = re.compile(r'^(.*?\b(?:PRIVATE\s+LIMITED|PVT\.?\s*LTD|LIMITED|LTD|LLP|LLC|INC|CO\.?))\b', re.IGNORECASE)
    lines = (text or "").splitlines()

    def _is_company_line(s: str) -> bool:
        if not s: return False
        U = s.upper().strip()
        if stop_tokens.search(U): return False
        if any(k in U for k in ["RECIPIENT", "ADDRESS", "NAME", "CONSIGNEE"]): return False
        if re.search(r'\b(PVT|PRIVATE|LTD|LIMITED|LLP|COMPANY|TRADING|CEMENT|ENGINEERS?|AGENCIES|AGENCY|SOLUTIONS|TECH|ENTERPRISES|LOGISTICS|SYSTEMS)\b', U): return True
        return U == s.strip() and 1 <= len(U.split()) <= 6 and len(U) >= 4

    def _clean_company_line(raw: str) -> Optional[str]:
        s = (raw or "").strip(" :-\\t")
        s = re.sub(r'[_\\[\\]\\{\\}\\|]+', ' ', s)
        m_stop = stop_tokens.search(s)
        if m_stop: s = s[:m_stop.start()].rstrip()
        m = suffix_pat.search(s)
        if m: s = m.group(1)
        s = re.sub(r'\s{2,}', ' ', s).strip(' ,:-.')
        return s if len(s) >= 3 else None

    for idx, line in enumerate(lines):
        m = header_re.search(line)
        if m:
            tail = (line[m.end():] or "").strip(" :-")
            if tail and _is_company_line(tail):
                res = _clean_company_line(tail)
                if res: return res
            for j in range(idx + 1, min(idx + 5, len(lines))):
                cand = (lines[j] or "").strip()
                if _is_company_line(cand):
                    res = _clean_company_line(cand)
                    if res: return res
                if stop_tokens.search(cand): break
    return None

def clean_destination(raw_dest: Optional[str]) -> Optional[str]:
    """Conservative cleaning for Destination field."""
    if not raw_dest: return None
    s = re.sub(r'^\s*DESTINATION\b[:\-\s]*', '', raw_dest, flags=re.IGNORECASE)
    s = re.sub(r'\([^)]*\)', ' ', s)
    s = re.sub(r'[^A-Za-z0-9\s\-/]', ' ', s)
    s = re.sub(r'\s+', ' ', s).strip().upper()
    return s if s else None

def clean_consignee(raw_consignee: Optional[str]) -> Optional[str]:
    """Cleaning for Consignee."""
    if not raw_consignee: return None
    s = raw_consignee.strip().replace('|', ' ')
    s = re.sub(r'^[\s\-\.:,;#\*]+', '', s)
    s = re.sub(r'\s{2,}', ' ', s).strip()
    return s if len(s) >= 3 else None

def extract_material_code_global(txt: str) -> Tuple[Optional[str], Optional[str]]:
    """Extract material code (OPC53, PPC53, etc.)"""
    U = txt.upper().replace('0', 'O').replace('1', 'I').replace('5', 'S')
    for code in ["OPC53", "PPC53", "OPC43", "PPC43", "OPC", "PPC", "PSC", "SRC"]:
        if code in U.replace(" ", ""):
            return ("PPC" if code == "PSC" else code), "global_search"
    return None, None

def extract_quantity_weight(images: List[Image.Image], text: str) -> Tuple[Optional[str], Optional[str]]:
    """Extract quantity weight"""
    num_pat = re.compile(r'\b[0-9OIlSs]+\.[0-9OIlSs]{3}\b')
    lines = (text or "").splitlines()
    for i, line in enumerate(lines):
        if re.search(r'\b(Quantity|Qty)\b', line, re.IGNORECASE):
            for offset in range(0, 5):
                if i + offset >= len(lines): break
                m = num_pat.search(lines[i + offset])
                if m:
                    cleaned = re.sub(r'[^0-9.]', '', _normalize_ocr_smudge(m.group(0)))
                    return cleaned, "quantity_text"
    for m in num_pat.finditer(text):
        cleaned = re.sub(r'[^0-9.]', '', _normalize_ocr_smudge(m.group(0)))
        return cleaned, "quantity_global"
    return None, None

def extract_destination(text: str) -> Optional[str]:
    """Extract destination city"""
    m = re.search(r'Destination\s*[:\-]\s*([^\n\r]+)', text, re.IGNORECASE)
    if m: return clean_destination(m.group(1))
    return None

def _build_flexible_pattern(word: str) -> str:
    """Builds a regex pattern that allows spaces and OCR artifacts between letters of a word."""
    return r'[\s.\-_,|]*'.join(list(word))

def extract_eway_bill(text: str, ocr_images: Optional[List[Image.Image]] = None) -> Optional[str]:
    """Extract E-Way Bill number - MORE ROBUST for SANKAGIRI"""
    if not text: return None
    
    # 1. Primary patterns (E-Way Bill No)
    patterns = [
        # Handles "E-Way Bill No", "E-W ay Blll", "EWB", etc
        re.compile(r'(?:E[\s.\-_,|]*W[\s.\-_,|]*B|E[\s.\-_,|]*Way[\s.\-_,|]*Bill)[\s.\-_,|]*(?:No|Num)?\.?\s*[:\-]?\s*([0-9OIlSs|\s]{12,})', re.IGNORECASE),
        re.compile(r'Bill\s*No[^\d]*([0-9|\s]{12,})', re.IGNORECASE),
    ]
    
    for pat in patterns:
        m = pat.search(text)
        if m:
            num = re.sub(r'[^0-9]', '', _normalize_ocr_smudge(m.group(1)))
            if len(num) == 12: return num
            
    # 2. Fallback: Any 12 digit number starting with 1, 2, or 5 (E-Way Bill range) near "Bill" or "Way"
    loose = re.findall(r'\b[125][0-9OIlSs]{11}\b', _normalize_ocr_smudge(text))
    if loose:
        # Check if "Bill" or "Way" is nearby in the raw text
        for candidate in loose:
            idx = text.find(candidate)
            if idx != -1:
                context = text[max(0, idx-50):min(len(text), idx+50)].lower()
                if any(k in context for k in ["bill", "way", "ewb", "valid"]):
                    return re.sub(r'[^0-9]', '', candidate)
                    
    return None

def extract_eway_expiry(text: str) -> Optional[str]:
    """Extract E-Way Bill expiry date/time - ENHANCED for smudged/mixed OCR"""
    if not text:
        return None

    # Build flexible letter-by-letter patterns
    ewb_flex = _build_flexible_pattern("EWB")
    eway_flex = _build_flexible_pattern("EWAY")
    valid_flex = _build_flexible_pattern("VALID")
    exp_flex = _build_flexible_pattern("EXP")
    
    # Enhanced date-time pattern that handles OCR errors in digits
    # Allows O, I, l, S mixed with digits
    datetime_pat = r'([0-9OIlSs]{1,2}[./-][0-9OIlSs]{1,2}[./-][0-9OIlSs]{2,4}\s+[0-9OIlSs]{1,2}:[0-9OIlSs]{2}(?::[0-9OIlSs]{2})?)'
    
    patterns = [
        # Flexible letter-by-letter patterns for smudged text
        r'E[\s.\-_,|]*W[\s.\-_,|]*B\s*(?:Exp|Expiry)\.?\s*[:\-]?\s*' + datetime_pat,
        r'E[\s.\-_,|]*W[\s.\-_,|]*A[\s.\-_,|]*Y[\s.\-_,|]*B[\s.\-_,|]*I[\s.\-_,|]*L[\s.\-_,|]*L\s*(?:Valid(?:ity)?|Valid\s*Upto)?\s*[:\-]?\s*' + datetime_pat,
        r'V[\s.\-_,|]*A[\s.\-_,|]*L[\s.\-_,|]*I[\s.\-_,|]*D\s*(?:Till|Upto|Until)?\s*[:\-]?\s*' + datetime_pat,
        r'Valid(?:ity)?\s*[:\-]?\s*' + datetime_pat,
        # Standard patterns for well-formed text
        r'(?:E-?Way\s*Bill\s*(?:Validity|Valid\s*Upto|Exp(?:iry)?)\s*[:\-]?\s*)([0-9OIlSs./-]+\s+[0-9OIlSs:]{4,})',
        r'(?:EWB\s*Exp\.\s*[:\-]?\s*)([0-9OIlSs./-]+\s+[0-9OIlSs:]{4,})',
        r'(?:Valid\s*(?:Till|Upto|Until)\s*[:\-]?\s*)([0-9OIlSs./-]+\s+[0-9OIlSs:]{4,})',
        r'(?:Expires?\s*(?:On|At)?\s*[:\-]?\s*)([0-9OIlSs./-]+\s+[0-9OIlSs:]{4,})',
    ]
    
    # Try logic
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
        if match:
            expiry = match.group(1).strip()
            # Normalize any OCR errors in the extracted date-time
            expiry = _normalize_ocr_smudge(expiry)
            return expiry
            
    # Fallback: search for any date-time pattern near "Valid" or "Expiry"
    m_loose = re.search(r'(?:Valid|Exp|Until)[^\n]{1,30}?([0-9OIlSs./-]{8,}\s+[0-9OIlSs:]{4,})', text, re.IGNORECASE)
    if m_loose:
        return _normalize_ocr_smudge(m_loose.group(1).strip())

    return None

def _fix_oversized_vehicle(plate: str) -> str:
    """Fix oversized vehicle numbers"""
    if not plate or len(plate) <= 10: return plate
    # Simplified fix: keep first 10 if it starts with letters
    if plate[:2].isalpha(): return plate[:10]
    return plate

def extract_vehicle(text: str, ocr_images: Optional[List[Image.Image]] = None) -> Optional[str]:
    """Extract vehicle number - SANKAGIRI optimized"""
    # SANKAGIRI Addition: Loose pattern fallback
    loose_patterns = [
        re.compile(r'\b[A-Z]{2}\s*[0-9]{1,2}\s*[A-Z]{1,3}\s*[0-9]{4}\b', re.IGNORECASE),
        re.compile(r'\b[A-Z]{2}[0-9]{1,2}[A-Z]{1,2}[0-9]{4}\b', re.IGNORECASE)
    ]
    
    # 1. Look for explicit labels
    m = re.search(r'(?:Vehicle|Wagon)\s*No\.?[^\w]*([A-Z0-9\d\s]{8,12})', text, re.IGNORECASE)
    if m:
        plate = re.sub(r'[^A-Z0-9]', '', _normalize_ocr_smudge(m.group(1)).upper())
        if 8 <= len(plate) <= 12: return _fix_oversized_vehicle(plate)
        
    # 2. Global search with loose patterns
    for pat in loose_patterns:
        matches = pat.findall(text)
        if matches:
            plate = re.sub(r'[^A-Z0-9]', '', matches[0].upper())
            return plate
            
    return None

# -------------------------
# Main Extraction Runner
# -------------------------
def run(
    pdf_path: str,
    *,
    tesseract_cmd: Optional[str] = None,
    poppler_path: Optional[str] = None,
    save_raw_path: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Two-Pass Extraction Architecture:
    
    PASS 1:
    - Google Document AI scan for ALL fields.
    - Tesseract OCR fallback if DocAI fails (401 Unauthorized etc).
    
    PASS 2:
    - Focused Bend-Crop scan for Delivery Address if Pass 1 fails.
    
    Returns: Complete RAW data dictionary with all fields
    """
    
    # Setup Tesseract
    _detect_tesseract(tesseract_cmd)
    poppler = _detect_poppler(poppler_path)

    # 1. Detect MIME Type
    mime_type, _ = mimetypes.guess_type(pdf_path)
    if not mime_type:
        ext = os.path.splitext(pdf_path)[1].lower()
        mime_type = 'image/jpeg' if ext in ['.jpg', '.jpeg'] else 'application/pdf'
    
    # PHASE A: Render/Load Images
    originals = []
    try:
        if mime_type == 'application/pdf':
            pages = convert_from_path(pdf_path, dpi=300, poppler_path=poppler)
            originals.extend(pages)
        else:
            img = Image.open(pdf_path).convert('RGB')
            originals.append(img)
    except Exception as e:
        logger.error(f"Failed to load input file: {e}")

    # PHASE B: Pass 1 OCR
    text = ""
    try:
        text = process_document_docai(pdf_path, mime_type=mime_type)
    except Exception:
        text = ""

    # Tesseract Fallback if DocAI fails
    if not text and originals:
        logger.warning("DocAI failed or returned empty. Starting Tesseract Fallback...")
        blocks = []
        for i, img in enumerate(originals):
            variants = _preprocess_variants_fast(img)
            for var in variants:
                blocks.extend(_ocr_configs_fast(var))
        text = _merge_text(blocks)
        logger.info(f"Tesseract Fallback extracted {len(text)} chars.")

    # EXTRACT FIELDS
    invoice_no = extract_invoice_no(text)
    invoice_date = extract_invoice_date(text, invoice_no)
    lr_no = extract_lr(text)
    consignee = extract_consignee(text)
    delivery_address = extract_delivery_address_docai(text)
    
    # Level 2 Robust Delivery Address
    if not delivery_address or "Address" in delivery_address:
         if originals:
             delivery_address = extract_delivery_address_robust(originals[0])

    weight, _ = extract_quantity_weight(originals, text)
    content_name, _ = extract_material_code_global(text)
    despatch_city = "SANKAGIRI" # Default for this branch
    destination = extract_destination(text)
    eway_no = extract_eway_bill(text)
    eway_expiry = extract_eway_expiry(text)
    vehicle_no = extract_vehicle(text)
    irn = extract_irn(text)
    driver_mobile = extract_driver_mobile(text)
    rate = extract_rate(text)

    # Final Mapping
    raw_data: Dict[str, Any] = {
        "Branch": "SANKAGIRI",
        "Consignment No": lr_no,
        "Source": "SANKAGIRI",
        "Destination": destination,
        "E-Way Bill No": eway_no,
        "E-Way Bill Date": invoice_date,
        "E-Way Bill Valid Upto": eway_expiry,
        "Consignor": "UltraTech Cement Limited",
        "Consignee": clean_consignee(consignee),
        "Billing Party": clean_consignee(consignee),
        "Delivery Address": delivery_address,
        "Vehicle": vehicle_no,
        "Driver Mobile": driver_mobile,
        "Date (ERP entry date)": invoice_date,
        "Invoice No": invoice_no,
        "Invoice Date": invoice_date,
        "Content Name (Goods Name)": content_name or "PPC",
        "Actual Weight": weight,
        "E-Way Bill No (Goods)": eway_no,
        "DeliveryaddressState": extract_delivery_address_state(text, delivery_address, destination),
        "IRN": irn,
        "GST Type": "Unregistered",
        "goods_type": "BAG" if text and "BAG" in text.upper() else "BULK",
        "Rate": rate
    }

    if save_raw_path:
        os.makedirs(os.path.dirname(save_raw_path), exist_ok=True)
        with open(save_raw_path, "w", encoding="utf-8") as f:
            json.dump(raw_data, f, indent=2)

    return raw_data

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf_path")
    args = parser.parse_args()
    res = run(args.pdf_path)
    print(json.dumps(res, indent=2))
