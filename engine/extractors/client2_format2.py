# engine/extractors/client2_format2.py
# -------------------------------------------------------------
# Client 2 - Format 2 Extractor (Refactored to Google Document AI)
# Previously: Client 1 - Format 3 (Legacy Tesseract/EasyOCR)
# 
# LOGIC:
# 1. Process document (PDF/Image) via Google Document AI
# 2. Iterate through "pages" in the DocAI response
# 3. Classify each page as INVOICE or CONSIGNMENT
# 4. Extract fields using Regex on the text
# 5. Pair Invoice + Consignment pages
# 6. Apply Data Transformation
# -------------------------------------------------------------

import os
import sys
import re
import json
import logging
import mimetypes
from typing import Dict, Any, List, Optional
from datetime import datetime

# Google Document AI Imports
from google.api_core.client_options import ClientOptions
from google.cloud import documentai

# Image handling
from PIL import Image

# Register HEIC opener if available & installed
try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

# Image size limit fix
Image.MAX_IMAGE_PIXELS = None

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

# -------------------------
# Logging
# -------------------------
logger = logging.getLogger(__name__)
if not logger.handlers:
    h = logging.StreamHandler()
    h.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))
    logger.addHandler(h)
logger.setLevel(logging.INFO)

# -------------------------
# Google Document AI Configuration
# -------------------------
# Same credentials as Client 1 (Format 1)
PROJECT_ID = "silken-obelisk-468109-i6"
LOCATION = "us"
PROCESSOR_ID = "91a3ccbac8c501f8"
CREDENTIALS_PATH = os.path.normpath(
    os.path.join(os.path.dirname(__file__), "..", "silken-obelisk-468109-i6-6cd0801ab952.json")
)


def get_docai_client():
    """Returns an authenticated Document AI client."""
    if not os.path.exists(CREDENTIALS_PATH):
        raise FileNotFoundError(f"Service account key not found at: {CREDENTIALS_PATH}")
    
    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = CREDENTIALS_PATH
    opts = ClientOptions(api_endpoint=f"{LOCATION}-documentai.googleapis.com")
    return documentai.DocumentProcessorServiceClient(client_options=opts)

def process_document_docai(file_path: str, mime_type: str = "application/pdf") -> documentai.Document:
    """
    Process a document using Google Document AI and return the full Document object.
    (We return the object, not just text, so we can access per-page info)
    """
    client = get_docai_client()
    name = client.processor_path(PROJECT_ID, LOCATION, PROCESSOR_ID)

    with open(file_path, "rb") as f:
        content = f.read()

    raw_document = documentai.RawDocument(content=content, mime_type=mime_type)
    request = documentai.ProcessRequest(name=name, raw_document=raw_document)

    logger.info(f"Sending to Google DocAI (Mime: {mime_type})...")
    result = client.process_document(request=request)
    return result.document

# -------------------------
# Crop Regions for Field-Specific Extraction
# Defined as (left%, top%, right%, bottom%) of page dimensions
# Tuned for JSW Cement Tax Invoice layout
# -------------------------
CROP_REGIONS = {
    "destination": (0.50, 0.30, 0.78, 0.42),
    "eway_bill": (0.00, 0.35, 0.50, 0.48),
    "weight": (0.50, 0.50, 0.75, 0.65),
    "consignee": (0.50, 0.12, 1.00, 0.32),
    "consignee": (0.50, 0.12, 1.00, 0.32),
    "delivery_address": (0.50, 0.12, 1.00, 0.32),
    "rate": (0.68, 0.50, 0.82, 0.58) # Tighter region for Rate Per MT (avoids Qty and Header above)
}

import tempfile
import io

def process_image_bytes_docai(image_bytes: bytes, mime_type: str = "image/png") -> str:
    """Process image bytes directly using DocAI and return OCR text."""
    client = get_docai_client()
    name = client.processor_path(PROJECT_ID, LOCATION, PROCESSOR_ID)
    raw_document = documentai.RawDocument(content=image_bytes, mime_type=mime_type)
    request = documentai.ProcessRequest(name=name, raw_document=raw_document)
    result = client.process_document(request=request)
    return result.document.text if result.document else ""

def crop_and_ocr_region(image: Image.Image, region_name: str) -> str:
    """Crop a specific region from the image and send to DocAI for OCR."""
    if region_name not in CROP_REGIONS:
        logger.warning(f"Unknown crop region: {region_name}")
        return ""
    region = CROP_REGIONS[region_name]
    w, h = image.size
    left, top, right, bottom = int(w * region[0]), int(h * region[1]), int(w * region[2]), int(h * region[3])
    logger.info(f"Cropping [{region_name}]: ({left}, {top}, {right}, {bottom}) from {w}x{h}")
    cropped = image.crop((left, top, right, bottom))
    buffer = io.BytesIO()
    cropped.save(buffer, format="PNG")
    try:
        text = process_image_bytes_docai(buffer.getvalue(), "image/png")
        logger.info(f"[{region_name}] OCR (first 80 chars): {text[:80] if text else 'EMPTY'}...")
        return text
    except Exception as e:
        logger.error(f"Crop OCR failed for {region_name}: {e}")
        return ""

def extract_destination_from_crop(crop_text: str) -> Optional[str]:
    """Extract destination from cropped Dispatch To region."""
    m = re.search(r'(?:Dispatch\s*To|Despatch\s*To)[:\s]*([A-Za-z\s\-]+)', crop_text, re.IGNORECASE)
    if m:
        dest = m.group(1).split('\n')[0].strip()
        if len(dest) > 2 and dest.upper() not in ["TO", "THE"]:
            return dest
    return None

def extract_eway_from_crop(crop_text: str) -> tuple:
    """Extract E-Way Bill Number and Validity Date from cropped region."""
    eway_no = re.search(r'\b(\d{12})\b', crop_text)
    eway_date = re.search(r'(\d{1,2}[\./\-]\d{1,2}[\./\-]\d{2,4})', crop_text)
    return (eway_no.group(1) if eway_no else None, 
            eway_date.group(1).replace('-', '.').replace('/', '.') if eway_date else None)

def extract_weight_from_crop(crop_text: str) -> Optional[str]:
    """Extract weight/quantity from cropped region."""
    m = re.search(r'\b([\d,]+\.?\d*)\s*(?:MT|KG|Qty)?', crop_text, re.IGNORECASE)
    if m:
        weight = m.group(1).replace(',', '')
        try:
            float(weight)
            return weight
        except:
            pass
    return None

def extract_consignee_from_crop(crop_text: str) -> Optional[str]:
    """Extract consignee name from cropped region."""
    lines = [l.strip() for l in crop_text.splitlines() if l.strip()]
    for line in lines:
        if len(line) > 10 and re.search(r'(PVT|LTD|LIMITED|COMPANY|INDUSTRIES|ENTERPRISES|FOUNDATIONS)', line, re.IGNORECASE):
            return line
    return None

def extract_delivery_address_from_crop(crop_text: str) -> Optional[str]:
    """Extract full delivery address from cropped region."""
    lines = [l.strip() for l in crop_text.splitlines() if l.strip()]
    address_lines = []
    collecting = False
    for line in lines:
        if re.search(r'recipient|consignee|name.*address', line, re.IGNORECASE):
            collecting = True
            continue
        if collecting:
            if re.match(r'^(gstin|state\s*:|place\s*of|dispatch)', line, re.IGNORECASE):
                if address_lines:
                    break
                continue
            if re.match(r'^\d+\s*:', line):
                continue
            address_lines.append(line)
            if len(address_lines) >= 5:
                break
    return ", ".join(address_lines) if address_lines else None

# -------------------------
# Extraction Helpers (Regex)
# -------------------------

def _normalize_ocr_smudge(text: str) -> str:
    """
    Normalize smudged/mixed OCR characters to their most likely values.
    Handles common OCR errors where characters are partially recognized.
    """
    if not text:
        return text
    
    # Character substitution map for smudged/mixed OCR
    ocr_fixes = {
        'O': '0',  # Letter O to digit 0
        'o': '0',
        'I': '1',  # Letter I to digit 1
        'l': '1',  # Lowercase L to digit 1
        'L': '1',  # Uppercase L to digit 1
        '|': '1',
        'S': '5',  # Letter S to digit 5
        's': '5',
        'Z': '2',  # Letter Z to digit 2
        'z': '2',
        'B': '8',  # Letter B to digit 8
        'g': '9',  # Lowercase g to digit 9
        'q': '9',
        'D': '0',  # Letter D to digit 0
        'i': '1',  # Lowercase i to digit 1
    }

    result = list(text)
    for i, char in enumerate(result):
        if char in ocr_fixes:
            result[i] = ocr_fixes[char]
    
    return ''.join(result)

def _normalize_money(s: str) -> Optional[str]:
    """Normalize currency amount string (Output with commas: 1,234.56)"""
    if not s:
        return None
    # Parse value (remove existing commas first)
    s_clean = s.replace(',', '')
    m = re.search(r'\d+(?:\.\d+)?', s_clean)
    if not m:
        return None
    val = float(m.group(0))
    # Format with commas
    return f"{val:,.2f}"

def extract_rate(text: str) -> Optional[str]:
    """Extract rate per unit - ENHANCED for smudged OCR (e.g., Rs. 6500/MT)"""
    # logger is defined globally in this file, or we can get it
    
    UNIT = r'(?:MT|M\.?T\.?|TON|TONNE|T|BAG|BAGS|KG|KGS|QUINTAL|QTL|METRIC\s*TON)'
    CURR = r'(?:Rs\.?|â‚¹|INR)\s*'
    # Enhanced amount pattern allowing OCR errors (O, I, l, S, ao) and optional commas/periods
    AMT = r'([0-9OIlSs]{1,5}(?:[,\.\s]?[0-9OIlSs]{1,3})*(?:\.[0-9OIlSsao]+)?)'
    
    patterns = [
        # SPECIFIC FIX: Rate Per MT followed by number on new line (from EasyOCR crop)
        # Handle "ate" (crop error), "Rate", missing currency, double dots
        (r'[Rr]?ate\s*Per\s*MT\s*[:\-\n]*\s*([0-9,.]+\.[0-9]+)', "Rate Per MT (Crop)"),
        
        # FALLBACK FOR CROP: Just text with 2 decimal places (e.g. 3,714.29)
        # Since we are cropping the Rate column specifically, any number with 2 decimals is likely the Rate.
        # We avoid 3 decimals to avoid picking up Weight (e.g. 40.020) if overlap occurs.
        (r'(?<!\.)\b([0-9]{1,3}(?:,[0-9]{3})*\.[0-9]{2})\b(?!\.)', "Standalone Rate (Crop Fallback)"),

        # Most specific first - @ symbol patterns
        (rf'@\s*{CURR}{AMT}\s*(?:Per|P[a-z]{{0,2}})\s*{UNIT}', "@ Rs.XXX Per MT"),
        (rf'@\s*{CURR}{AMT}\s*/\s*{UNIT}', "@ Rs.XXX/MT"),
        # Standard patterns
        (rf'@\s*{CURR}?{AMT}\s*(?:Per|/)\s*{UNIT}\b', "@ Rs.XXX Per/MT word boundary"),
        (rf'(?:Freight|Rate|Price)[^.\n\r]{{0,120}}{CURR}?{AMT}\s*(?:Per|/)\s*{UNIT}\b', "Freight/Rate/Price"),
        (rf'{CURR}{AMT}\s*(?:Per|/)\s*{UNIT}\b', "Rs.XXX Per/MT"),
        (rf'(?:Per|/)\s*{UNIT}\s*[:\-]?\s*{CURR}{AMT}\b', "Per MT: Rs.XXX"),
        (rf'\bRate\s*(?:Per|/)\s*{UNIT}\s*[:\-]?\s*{CURR}?{AMT}\b', "Rate Per MT"),
        # Enhanced patterns 
        (rf'Limited\s*@\s*{CURR}{AMT}\s*(?:Per|/)\s*{UNIT}', "Limited @ Rs.XXX"),
        (rf'{CURR}{AMT}[.\s]*(?:Per|/)\s*{UNIT}', "Rs.XXX.Per MT (loose)"),
        (rf'@\s*{CURR}{AMT}[.\s]*(?:ao|oo|OO)\s*(?:Per|/)\s*{UNIT}', "@ Rs.XXXao Per MT"),
    ]
    
    for pat, desc in patterns:
        m = re.search(pat, text, re.IGNORECASE | re.DOTALL)
        if m:
            amount_str = m.group(1)
            # Normalize OCR errors comprehensively
            amount_str = _normalize_ocr_smudge(amount_str)
            # Additional fixes for common rate OCR errors
            amount_str = amount_str.replace('ao', '00').replace('oo', '00').replace('OO', '00')
            
            # Fix double dots (3.969.52 -> 3969.52)
            if amount_str.count('.') > 1:
                # Keep only the last dot
                parts = amount_str.rsplit('.', 1)
                amount_str = parts[0].replace('.', '') + '.' + parts[1]

            # Intelligent comma handling:
            # If both comma and dot exist (e.g. 3,619.05), comma is thousands separator -> remove it.
            # If only comma exists (e.g. 619,05), it's likely a misread decimal point -> replace with dot.
            if ',' in amount_str and '.' in amount_str:
                amount_str = amount_str.replace(',', '')
            else:
                amount_str = amount_str.replace(',', '.')
            
            # Normal money normalization
            normalized = _normalize_money(amount_str)
            if normalized:
                logger.info(f"[Rate] Found ({desc}): {normalized}")
                return normalized
    
    # FALLBACK: Very lenient pattern - just Rs + number + MT anywhere nearby
    fallback = re.search(rf'{CURR}([0-9OIlSs,.]+).*?{UNIT}', text, re.IGNORECASE | re.DOTALL)
    if fallback:
        amount_str = fallback.group(1)
        amount_str = _normalize_ocr_smudge(amount_str)
        amount_str = amount_str.replace('ao', '00').replace('oo', '00').replace('OO', '00')
        amount_str = amount_str.replace(',', '.')
        normalized = _normalize_money(amount_str)
        if normalized:
            logger.info(f"[Rate] Found (Fallback): {normalized}")
            return normalized

    return None


def get_page_text(document: documentai.Document, page_index: int) -> str:
    """Helper to extract text for a specific page from the full DocAI response."""
    # DocAI stores all text in `document.text`.
    # `document.pages[i].layout.text_anchor` tells us which segment belongs to the page.
    # But for a simple approach, we can assume pages are sequential segments?
    # Actually, safely we should rely on the page object.
    
    # DocAI pages logic:
    page = document.pages[page_index]
    
    # Concatenate text segments for this page
    # TextAnchor contains list of text_segments
    text_segments = page.layout.text_anchor.text_segments
    full_text = document.text
    
    page_text = ""
    for segment in text_segments:
        start_index = int(segment.start_index)
        end_index = int(segment.end_index)
        page_text += full_text[start_index:end_index]
        
    return page_text

def extract_gc_number(text: str) -> Optional[str]:
    """Extract GC Number from Consignment Page (Regex)."""
    # Look for G.C. No / GC Number triggers
    patterns = [
        r'G\.?C\.?\s*No\.?[:\-\s]*(\d{4,6})',
        r'GC\s*Number[:\-\s]*(\d{4,6})',
        r'Consignment\s*No[:\-\s]*(\d{4,6})'
    ]
    for pat in patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            return m.group(1)
            
    # Fallback: rapidocr logic fallback was just looking for 5 digits starting with 1
    # We can be a bit more generic or look for top-right text if we had layout info
    # For now, regex search for 5 digit number that might be it
    candidates = re.findall(r'\b(1\d{4})\b', text)
    if candidates:
        return candidates[0]
        
    return None

def extract_branch(text: str) -> Optional[str]:
    """
    Extract Branch Name using the branch_extractor module.
    Uses fuzzy matching to handle OCR errors (POTTANER -> POTTANERI).
    Maps Salem -> POTTANERI for JSW Cement.
    """
    # Try to use the dedicated branch extractor with fuzzy matching
    try:
        from engine.extractors.branch_extractor import extract_branch_refined
        branch = extract_branch_refined(text)
        if branch:
            # Map Salem -> POTTANERI (JSW Cement specific)
            if branch.upper() == "SALEM":
                return "POTTANERI"
            return branch
    except ImportError:
        pass
    
    # Fallback: Simple keyword search
    known_branches = ["POTTANERI", "TADIPATRI", "QUATRZ", "ARAKKONAM", "MAGDI", "HOSUR", "NANDYAL"]
    text_upper = text.upper()
    
    for branch in known_branches:
        if branch in text_upper:
            return branch
    
    # Special case: SALEM -> POTTANERI
    if "SALEM" in text_upper:
        return "POTTANERI"
            
    return None

def extract_invoice_date(text: str) -> Optional[str]:
    """Extract Invoice Date (DD.MM.YYYY or similar)."""
    # Search for "Invoice Date: ..."
    patterns = [
        r'Invoice\s*Date\s*[:\-\.]+\s*(\d{2}[\./\-]\d{2}[\./\-]\d{4})',
        r'Date\s*[:\-\.]+\s*(\d{2}[\./\-]\d{2}[\./\-]\d{4})'
    ]
    for p in patterns:
        m = re.search(p, text, re.IGNORECASE)
        if m:
            val = m.group(1).replace('-', '.').replace('/', '.')
            return val
            
    # Fallback: Just look for date pattern
    m = re.search(r'\b(\d{2}\.\d{2}\.\d{4})\b', text)
    if m:
        return m.group(1)
    return None

def extract_invoice_number(text: str) -> Optional[str]:
    """Extract 10-digit Invoice Number."""
    # Trigger: "Invoice No", "Inv No", "Internal Number"
    patterns = [
        r'(?:Invoice|Inv|Internal)\s*(?:No|Number)\.?[^:0-9]*[:\-\s]*(\d{10})',
        r'(\d{10})' # Fallback: any 10 digit number? risky, use strictly if others fail
    ]
    
    for p in patterns:
        m = re.search(p, text, re.IGNORECASE)
        if m:
            return m.group(1)
    return None

def extract_vehicle_no(text: str) -> Optional[str]:
    """Extract Vehicle Number (Indian Format)."""
    # Look for 'Vehicle No' label
    # Pattern: TN 28 AB 1234 (stripped spaces -> TN28AB1234)
    patterns = [
        r'Vehicle\s*No\.?[^:A-Z0-9]*([A-Z]{2}\s*[0-9]{1,2}\s*[A-Z]{1,3}\s*[0-9]{3,4})',
        r'Vehicle\s*Number\.?[^:A-Z0-9]*([A-Z]{2}\s*[0-9]{1,2}\s*[A-Z]{1,3}\s*[0-9]{3,4})'
    ]
    
    for p in patterns:
        m = re.search(p, text, re.IGNORECASE)
        if m:
            return m.group(1).replace(' ', '').upper()
            
    # Fallback: Look for generic plate pattern anywhere
    m = re.search(r'\b([A-Z]{2}[0-9]{1,2}[A-Z]{1,3}[0-9]{3,4})\b', text)
    if m:
        return m.group(1)
    return None

def extract_delivery_address_state(full_text: str) -> Optional[str]:
    """
    Extract Delivery Address State strictly by looking for 'State' or 'Place of Supply' labels.
    Handles variations in spacing and newlines between label and value.
    """
    if not full_text:
        return None
        
    INDIAN_STATES = [
        "ANDHRA PRADESH", "ARUNACHAL PRADESH", "ASSAM", "BIHAR", "CHHATTISGARH", 
        "GOA", "GUJARAT", "HARYANA", "HIMACHAL PRADESH", "JHARKHAND", "KARNATAKA", 
        "KERALA", "MADHYA PRADESH", "MAHARASHTRA", "MANIPUR", "MEGHALAYA", "MIZORAM", 
        "NAGALAND", "ODISHA", "PUNJAB", "RAJASTHAN", "SIKKIM", "TAMIL NADU", 
        "TELANGANA", "TRIPURA", "UTTAR PRADESH", "UTTARAKHAND", "WEST BENGAL",
        "TAMILNADU", "PUDUCHERRY", "DELHI"
    ]

    # Pre-clean for common OCR label artifacts
    clean_text = re.sub(r'S\s*t\s*a\s*t\s*e\s*:', 'State:', full_text, flags=re.IGNORECASE)

    # 1. Target the Delivery/Recipient block first to avoid Consignor's state
    # Added "Ship To" and "Sold To" variants
    delivery_match = re.search(r'(?:Delivery\s*Address|Address\s*of\s*Delivery|Recipient|Consignee|Ship\s*to|Sold\s*to)', clean_text, re.IGNORECASE)
    search_area = clean_text[delivery_match.end():delivery_match.end()+2000] if delivery_match else clean_text

    # 2. Flexible patterns to handle potential multiple spaces or newlines
    patterns = [
        # Look for "State:" then anything until an actual state name is found
        r'State\s*[:\-]\s*(.*?)(?:\n\n|\s{3,}|State\s*Code|GST|$)',
        r'Place\s*of\s*Supply\s*[:\-]\s*(.*?)(?:\n\n|\s{3,}|$)',
        r'State\s+\d{1,2}\s*[:\-]?\s*(.*?)(?:\n\n|\s{3,}|$)'
    ]
    
    for pattern in patterns:
        matches = re.finditer(pattern, search_area, re.IGNORECASE | re.DOTALL)
        for match in matches:
            candidate = match.group(1).strip()
            # If candidate spans multiple lines, join them temporarily to check for state
            candidate_single_line = re.sub(r'\s+', ' ', candidate).upper()
            
            for s in INDIAN_STATES:
                if s in candidate_single_line:
                    return s
                    
    # Final fallback within search area: check if any state appears in the address lines
    for s in INDIAN_STATES:
        if re.search(r'\b' + re.escape(s) + r'\b', search_area, re.IGNORECASE):
            return s
    
    return None

def extract_eway_bill(text: str) -> Optional[str]:
    """
    Extract 12-digit E-Way Bill Number.
    Handles DocAI block-based output where label and value are on different lines.
    """
    lines = text.split('\n')
    
    # Find E-Way line and look for 12-digit number on same or following lines
    for i, line in enumerate(lines):
        if re.search(r'E-?Way', line, re.IGNORECASE):
            # Check same line
            m = re.search(r'(\d{12})', line)
            if m:
                logger.info(f"[E-Way] Found on same line: {m.group(1)}")
                return m.group(1)
            
            # DocAI: check next few lines
            for j in range(i + 1, min(i + 5, len(lines))):
                m = re.search(r'(\d{12})', lines[j])
                if m:
                    logger.info(f"[E-Way] Found on line {j}: {m.group(1)}")
                    return m.group(1)
            break
    
    # Fallback: any 12-digit number
    m = re.search(r'\b(\d{12})\b', text)
    if m:
        return m.group(1)
    return None

def extract_destination(text: str) -> Optional[str]:
    """
    Extract destination from 'Dispatch To' field.
    Handles DocAI block-based output where label and value are on different lines.
    """
    lines = text.split('\n')
    
    # Find 'Dispatch To' line and look for value on same line or following lines
    for i, line in enumerate(lines):
        if re.search(r'Dispatch\s*To', line, re.IGNORECASE):
            # Check if value is on same line (Tesseract style)
            m = re.search(r'Dispatch\s*To\s*[:\-\.]*\s*([A-Za-z][A-Za-z\s\-]+)', line, re.IGNORECASE)
            if m:
                dest = m.group(1).strip()
                if len(dest) > 3 and "INCOTERMS" not in dest.upper() and "Shipment" not in dest:
                    logger.info(f"[Destination] Found on same line: {dest}")
                    return dest
            
            # DocAI style: value is on a later line (check next 10 lines)
            for j in range(i + 1, min(i + 12, len(lines))):
                candidate = lines[j].strip()
                # Skip known field labels
                if re.match(r'^(Shipment|SP/|Transporter|LR\s*No|Ack|State|GSTN|\d+\s+Tamil)', candidate, re.IGNORECASE):
                    continue
                # Skip numeric lines
                if re.match(r'^\d+$', candidate):
                    continue
                # Skip empty/short
                if len(candidate) < 3:
                    continue
                # Valid destination: alphabetic, 3+ chars
                if re.match(r'^[A-Za-z][A-Za-z\s\-]+$', candidate):
                    logger.info(f"[Destination] Found on line {j}: {candidate}")
                    return candidate
            break
    
    # Fallback: Place of Supply
    m = re.search(r'(?:Place\s*of\s*Supply|Destination)\s*[:\-\.]*\s*([A-Za-z][A-Za-z\s\-]+)', text, re.IGNORECASE)
    if m:
        dest = m.group(1).split('\n')[0].strip()
        return dest
        
    return None


def extract_eway_date(text: str) -> Optional[str]:
    """
    Extract E-Way Validity Date.
    Handles DocAI block-based output where date appears after E-Way line.
    Format: "561922523524 - 13.12.2025"
    """
    lines = text.split('\n')
    
    # Find E-Way line and look for date on following lines
    for i, line in enumerate(lines):
        if re.search(r'E-?Way|Validity', line, re.IGNORECASE):
            # Check next few lines for "12-digit - date" pattern
            for j in range(i, min(i + 5, len(lines))):
                # Pattern: 12-digit number followed by date
                m = re.search(r'\d{12}\s*[-]\s*(\d{1,2}[\./\-]\d{1,2}[\./\-]\d{2,4})', lines[j])
                if m:
                    date_val = m.group(1).replace('/', '.').replace('-', '.')
                    logger.info(f"[E-Way Date] Found: {date_val}")
                    return date_val
            break
    
    # Fallback: standard patterns
    patterns = [
        r'(?:Valid\s*Upto|Validity|Expiry)\s*[:\-\.]*\s*(\d{1,2}[\./\-]\d{1,2}[\./\-]\d{2,4})',
        r'(\d{1,2}[\./\-]\d{1,2}[\./\-]\d{2,4})\s*(?:Valid|Upto)'
    ]
    for p in patterns:
        m = re.search(p, text, re.IGNORECASE)
        if m:
            return m.group(1).replace('-', '.').replace('/', '.')
            
    return None

def extract_consignee_docai(text_lines: List[str]) -> Optional[str]:
    """
    Extract Consignee company name from text lines.
    Returns ONLY the first line (company name), not the full address.
    """
    text_str = "\n".join(text_lines)
    # Regex to find Consignee block
    m = re.search(r'(?:Name\s*&|and\s*Address\s*of\s*)?(?:Consignee|Recipient)[^:\n]*[:\-\s]*\n([\s\S]{1,500}?)(\n\s*(?:GSTIN|State|Place|Description|Product|E-Way))', text_str, re.IGNORECASE)
    
    if m:
        block = m.group(1).strip()
        # Get first valid line only (company name)
        for line in block.splitlines():
            line = line.strip()
            if not line: 
                continue
            if re.match(r'^(GSTIN|State|Place|Phone|Email)', line, re.IGNORECASE):
                break
            # Return first valid line (company name)
            logger.info(f"[Consignee] Found: {line}")
            return line
    
    return None

def extract_delivery_address_docai(text: str) -> Optional[str]:
    """
    Extract Delivery Address from DocAI text.
    Handles block-based output where Consignee header and address lines are separate.
    """
    lines = text.split('\n')
    
    # Find Consignee/Recipient/Delivery header line
    start_idx = None
    for i, line in enumerate(lines):
        if re.search(r'(Consignee|Recipient|Delivery\s*Address|Ship\s*To)', line, re.IGNORECASE):
            if re.search(r'(Name|Address)', line, re.IGNORECASE):
                start_idx = i
                break
    
    if start_idx is None:
        return None
    
    # Collect address lines after header (skip the company name which is first line)
    address_lines = []
    for j in range(start_idx + 2, min(start_idx + 10, len(lines))):  # Skip company name line
        line = lines[j].strip()
        if not line:
            continue
        
        # STOP MARKERS
        if re.match(r'^(FREIGHT|Invoice|Qty|Rate|PAID|State\s*:|GSTIN|E-Way|Description)', line, re.IGNORECASE):
            break
        if re.match(r'^(Phone|Email|Mob|GST)', line, re.IGNORECASE):
            break
        
        # Skip very short lines (OCR noise)
        if len(line) < 3:
            continue
            
        # Skip numeric-only lines (not pincodes)
        if re.match(r'^\d+$', line) and len(line) != 6:
            continue
        
        address_lines.append(line)
        
        # Stop if we find "INDIA" (end of address)
        if 'INDIA' in line.upper():
            break
    
    if address_lines:
        result = ", ".join(address_lines)
        logger.info(f"[Delivery Address] Found: {result[:50]}...")
        return result
    
    return None

def extract_actual_weight(text: str) -> Optional[str]:
    """
    Extract Actual Weight (Qty in MT).
    Handles DocAI block-based output where label and value are on different lines.
    """
    lines = text.split('\n')
    
    # Find 'Qty in MT' line and look for numeric value on following lines
    for i, line in enumerate(lines):
        if re.search(r'Qty\s*(?:in)?\s*MT', line, re.IGNORECASE):
            # Check next few lines for weight value (XX.XXX format)
            for j in range(i + 1, min(i + 5, len(lines))):
                candidate = lines[j].strip()
                # Look for decimal number (e.g., 40.160)
                m = re.search(r'^([\d,]+\.\d{2,3})$', candidate)
                if m:
                    weight = m.group(1).replace(',', '')
                    logger.info(f"[Weight] Found on line {j}: {weight}")
                    return weight
            break
    
    # Fallback: existing patterns
    patterns = [
        r'(?:Actual|Net)\s*Weight[^:0-9]*(\d+\.\d{3})\s*(?:MT|KGS)?',
        r'Quantity[^:0-9]*(\d+\.\d{3})\s*(?:MT|KGS)?',
        r'(\d+\.\d{3})\s*MT'
    ]
    
    for p in patterns:
        m = re.search(p, text, re.IGNORECASE)
        if m:
            return m.group(1)
            
    return None

def extract_product_category(text: str) -> str:
    """Map keywords to category."""
    upper = text.upper()
    if "PPC" in upper: return "PPC"
    if "OPC" in upper: return "OPC"
    if "GGBS" in upper: return "GGBS"
    if "BOPP" in upper or "LAMINATED" in upper: return "BOPP BAG"
    return "UNKNOWN"

def extract_pan_gst(text: str) -> tuple[Optional[str], Optional[str]]:
    """Extract PAN and GSTIN."""
    pan, gst = None, None
    
    # GSTIN
    m_gst = re.search(r'GSTIN[:\-\s]*([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1})', text, re.IGNORECASE)
    if m_gst:
        gst = m_gst.group(1)
        
    # PAN (Found or Derived from GST)
    if gst:
        pan = gst[2:12]
    else:
        m_pan = re.search(r'PAN[:\-\s]*([A-Z]{5}[0-9]{4}[A-Z]{1})', text, re.IGNORECASE)
        if m_pan:
            pan = m_pan.group(1)
            
    return pan, gst

# -------------------------
# Main Logic
# -------------------------

def extract_format3_data(file_path: str) -> Dict[str, Any]:
    """
    Process file page-by-page and extract data.
    """
    result = {
        "pages": [],
        "status": "success",
        "error_message": None
    }
    
    # 1. Detect MIME
    mime_type, _ = mimetypes.guess_type(file_path)
    if not mime_type:
        ext = os.path.splitext(file_path)[1].lower()
        if ext in ['.jpg', '.jpeg']: mime_type = 'image/jpeg'
        elif ext == '.png': mime_type = 'image/png'
        elif ext in ['.heic', '.heif']: mime_type = 'image/heic'
        elif ext == '.webp': mime_type = 'image/webp'
        else: mime_type = 'application/pdf'
        
    logger.info(f"Detected MIME: {mime_type}")
    
    try:
        # 2. Call DocAI
        doc = process_document_docai(file_path, mime_type)
        logger.info(f"DocAI returned {len(doc.pages)} pages")
        
        # 3. Iterate Pages
        for i, page in enumerate(doc.pages):
            page_num = i + 1
            text = get_page_text(doc, i)
            
            page_data = {"page": page_num, "type": "UNKNOWN"}
            
            # Classification
            if "CONSIGNMENT" in text.upper() and "NOTE" in text.upper():
                page_data["type"] = "CONSIGNMENT"
                page_data["gc_number"] = extract_gc_number(text)
                logger.info(f"Page {page_num}: CONSIGNMENT (GC: {page_data.get('gc_number')})")
            else:
                page_data["type"] = "INVOICE"
                # Extract fields from full text (DocAI block-based)
                page_data["branch"] = extract_branch(text)
                page_data["invoice_date"] = extract_invoice_date(text)
                page_data["delivery_address_state"] = extract_delivery_address_state(text)
                page_data["invoice_number"] = extract_invoice_number(text)
                page_data["vehicle_no"] = extract_vehicle_no(text)
                page_data["product_category"] = extract_product_category(text)
                
                # Consignor (Fixed as JSW CEMENT LIMITED per user request)
                page_data["consignor"] = "JSW CEMENT LIMITED"
                page_data["pan_no"], page_data["gst_no"] = extract_pan_gst(text)
                
                # --- Use EASYOCR (User requested ONNX/EasyOCR due to AVX2 limits) ---
                try:
                    from pdf2image import convert_from_path
                    import cv2
                    import numpy as np
                    import easyocr
                    
                    # Load page image
                    if mime_type == 'application/pdf':
                        pages_images = convert_from_path(file_path, first_page=page_num, last_page=page_num)
                        page_image = pages_images[0] if pages_images else None
                    else:
                        page_image = Image.open(file_path)
                    
                    if page_image:
                        # Convert to CV2
                        img_cv = cv2.cvtColor(np.array(page_image), cv2.COLOR_RGB2BGR)
                        h, w = img_cv.shape[:2]
                        
                        # EasyOCR on full page
                        # User requested "ondx runtime easyocr". 
                        reader = easyocr.Reader(['en']) 
                        results = reader.readtext(img_cv, detail=0)
                        ocr_text = "\n".join(results)
                        
                        # --- RATE EXTRACTION (CROP + EASYOCR) ---
                        # User specifically requested: "crop and do ocr" for rate
                        if "rate" in CROP_REGIONS:
                            region = CROP_REGIONS["rate"]
                            cw, ch = img_cv.shape[1], img_cv.shape[0]
                            left = int(cw * region[0])
                            top = int(ch * region[1])
                            right = int(cw * region[2])
                            bottom = int(ch * region[3])
                            
                            logger.info(f"Cropping [rate] for EasyOCR: ({left}, {top}, {right}, {bottom})")
                            # Crop: image[y:y+h, x:x+w] -> image[top:bottom, left:right]
                            rate_crop = img_cv[top:bottom, left:right]
                            
                            # Run EasyOCR on just the crop
                            rate_results = reader.readtext(rate_crop, detail=0)
                            rate_text = "\n".join(rate_results)
                            logger.info(f"[Rate EasyOCR] Cropped Text: {rate_text[:60]}...")
                            
                            # Extract using the helper
                            rate_val = extract_rate(rate_text)
                            if rate_val:
                                page_data["rate"] = rate_val
                                logger.info(f"[Rate EasyOCR] Found in crop: {rate_val}")
                        
                                logger.info(f"[Rate EasyOCR] Found in crop: {rate_val}")
                    
                except Exception as e:
                    logger.warning(f"EasyOCR fallback failed: {e}")
                
                # Extract Rate using OCR text if available
                # Logic moved inside the EasyOCR block for cropping, but fallback here
                if not page_data.get("rate"):
                     # Try full page OCR text if crop failed
                     if 'ocr_text' in locals() and ocr_text:
                         page_data["rate"] = extract_rate(ocr_text)
                     else:
                        # Fallback to DocAI text
                        page_data["rate"] = extract_rate(text)

                # Fallback to DocAI if OCR didn't find values
                if not page_data.get("destination"):
                    page_data["destination"] = extract_destination(text)
                if not page_data.get("eway_bill_no"):
                    page_data["eway_bill_no"] = extract_eway_bill(text)
                if not page_data.get("eway_date"):
                    page_data["eway_date"] = extract_eway_date(text)
                
                # Weight
                page_data["actual_weight"] = extract_actual_weight(text)
                
                # Consignee and Delivery Address
                page_data["consignee"] = extract_consignee_docai(text.splitlines())
                page_data["delivery_address"] = extract_delivery_address_docai(text)
                
                logger.info(f"Page {page_num}: INVOICE (No: {page_data.get('invoice_number')}, Dest: {page_data.get('destination')}, EWayDate: {page_data.get('eway_date')})")
            
            result["pages"].append(page_data)
            
    except Exception as e:
        logger.error(f"DocAI Processing failed: {e}", exc_info=True)
        result["status"] = "error"
        result["error_message"] = str(e)
        
    return result

def pair_invoice_consignment(pages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Pair Invoice pages with Consignment pages.
    Assumption: Order is somewhat sequential or we greedily pair.
    """
    invoices = [p for p in pages if p.get("type") == "INVOICE"]
    consignments = [p for p in pages if p.get("type") == "CONSIGNMENT"]
    
    records = []
    
    # Sequential pairing
    for i, inv in enumerate(invoices):
        consignment_part = consignments[i] if i < len(consignments) else {}
        
        record = {
            "Branch": inv.get("branch"),
            "Source": inv.get("branch"),
            "Date": inv.get("invoice_date"),
            "Invoice Date": inv.get("invoice_date"),
            "Invoice No": inv.get("invoice_number"),
            "Destination": inv.get("destination"),
            "Vehicle": inv.get("vehicle_no"),
            "EWayBillNo": inv.get("eway_bill_no"),
            "E-Way Bill NO": inv.get("eway_bill_no"),
            "E-WayBill ValidUpto": inv.get("eway_date"),
            "E-Way Bill Date": inv.get("invoice_date"),
            "GSTType": "Unregistered",
            "ContentName": inv.get("product_category"),
            "Consignor": inv.get("consignor"),
            "Consignee": inv.get("consignee"),
            "Delivery Address": inv.get("delivery_address"),
            "ActualWeight": inv.get("actual_weight"),
            "Rate": inv.get("rate"),
            "ConsignmentNo": consignment_part.get("gc_number"),
            "DeliveryaddressState": inv.get("delivery_address_state")
        }
        records.append(record)
        
    return records


def _handle_pottaneri_consignment(raw_data: Dict[str, Any]):
    """If ConsignmentNo is missing, generate an auto-incrementing one starting from 15196."""
    if raw_data.get("ConsignmentNo"):
        return  # Already found from GC Note page, no need to auto-generate
    
    counter_file = os.path.join(os.path.dirname(__file__), "pottaneri_counter.json")
    start_no = 15196
    
    try:
        current_count = start_no
        if os.path.exists(counter_file):
            with open(counter_file, "r") as f:
                data = json.load(f)
                current_count = data.get("next_no", start_no)
        
        raw_data["ConsignmentNo"] = str(current_count)
        logger.info(f"Generated auto ConsignmentNo for Pottaneri: {current_count}")
        
        with open(counter_file, "w") as f:
            json.dump({"next_no": current_count + 1}, f)
            
    except Exception as e:
        logger.error(f"Failed to handle Pottaneri counter: {e}")


def run(file_path: str) -> Dict[str, Any]:
    """
    Entry point.
    """
    result = extract_format3_data(file_path)
    
    if result.get("status") != "success":
        return {"error": result.get("error_message")}
        
    records = pair_invoice_consignment(result.get("pages", []))
    
    if not records:
        return {"error": "No valid Invoice+Consignment data found."}
        
    # Standard: return first record
    raw_data = records[0]
    
    # Transformation
    try:
        from .data_transformation import transform_extracted_data
        t_res = transform_extracted_data(raw_data)
        if t_res["transformed"]:
            raw_data = t_res["data"]
            logger.info("Data transformation applied.")
    except Exception as e:
        logger.warning(f"Data transformation skipped: {e}")

    # Handle Pottaneri auto-generation for ConsignmentNo
    _handle_pottaneri_consignment(raw_data)
        
    return raw_data
