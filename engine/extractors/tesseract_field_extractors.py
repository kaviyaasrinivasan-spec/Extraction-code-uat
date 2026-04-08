# engine/extractors/tesseract_field_extractors.py
# -------------------------------------------------------------
# Tesseract-based crop extractors for specific fields
# Used by client2_format2.py for fields that need line-by-line OCR
# Extracted from client1_format3.py (Tesseract approach)
# -------------------------------------------------------------

import os
import re
import logging
import cv2
import pytesseract
import numpy as np
from PIL import Image
from typing import Optional, Tuple
from difflib import SequenceMatcher

logger = logging.getLogger(__name__)

# -------------------------
# EasyOCR (optional fallback)
# -------------------------
_easyocr_reader = None

def _get_easyocr_reader():
    global _easyocr_reader
    if _easyocr_reader is None:
        try:
            import easyocr
            _easyocr_reader = easyocr.Reader(['en'], gpu=False, verbose=False)
        except Exception as e:
            logger.warning(f"EasyOCR not available: {e}")
    return _easyocr_reader


# -------------------------
# Destination Extraction (Tesseract)
# -------------------------
def extract_destination_tesseract(page_image: Image.Image) -> Optional[str]:
    """
    Extract destination from 'Dispatch To' field using Tesseract line-by-line OCR.
    Crops the relevant region and applies regex on line-based text.
    """
    img_cv = cv2.cvtColor(np.array(page_image), cv2.COLOR_RGB2BGR)
    height, width = img_cv.shape[:2]
    
    # Crop region: Right side, upper-mid section (where Dispatch To typically is)
    crop_y1, crop_y2 = int(height * 0.25), int(height * 0.45)
    crop_x1, crop_x2 = int(width * 0.45), int(width * 0.85)
    
    roi = img_cv[crop_y1:crop_y2, crop_x1:crop_x2]
    
    # OCR with line-based mode
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    text = pytesseract.image_to_string(gray, config='--psm 6')
    
    # Search for Dispatch To pattern
    lines = text.split('\n')
    for line in lines:
        if re.search(r'dispatch\s*to', line, re.IGNORECASE):
            match = re.search(r'Dispatch\s*To\s*[:\s]*([A-Za-z][A-Za-z\s\-]+)', line, re.IGNORECASE)
            if match:
                dest = match.group(1).strip()
                # Clean up noise
                stop_words = ['incoterms', 'for-door', 'delivery', 'shipment', 'from']
                words = dest.split()
                clean_words = []
                for w in words:
                    if w.lower() in stop_words:
                        break
                    if len(w) == 1 and w.lower() not in ['a']:
                        continue
                    clean_words.append(w)
                dest = ' '.join(clean_words).strip()
                if len(dest) >= 3:
                    logger.info(f"[Destination Tesseract] Found: {dest}")
                    return dest
    
    return None


# -------------------------
# E-Way Bill Extraction (Tesseract)
# -------------------------
def extract_eway_tesseract(page_image: Image.Image) -> Tuple[Optional[str], Optional[str]]:
    """
    Extract E-Way Bill Number (12-digit) and Validity Date using Tesseract.
    Returns: (eway_no, eway_date)
    """
    img_cv = cv2.cvtColor(np.array(page_image), cv2.COLOR_RGB2BGR)
    height, width = img_cv.shape[:2]
    
    # Crop region: Left side, mid section (where E-Way typically is)
    crop_y1, crop_y2 = int(height * 0.30), int(height * 0.50)
    crop_x1, crop_x2 = int(width * 0.00), int(width * 0.55)
    
    roi = img_cv[crop_y1:crop_y2, crop_x1:crop_x2]
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    text = pytesseract.image_to_string(gray, config='--psm 6')
    
    eway_no = None
    eway_date = None
    
    # E-Way Number patterns
    label_patterns = [
        r'E-Way\s*No',
        r'E-Way\s*Bill\s*No',
        r'E-Way\s*No/Validity',
        r'E-WayNo',
    ]
    
    for pattern in label_patterns:
        regex = rf'({pattern})[^0-9\n]*(\d{{12}})'
        match = re.search(regex, text, re.IGNORECASE)
        if match:
            eway_no = match.group(2)
            break
    
    if not eway_no:
        # Fallback: any 12-digit number
        m = re.search(r'\b(\d{12})\b', text)
        if m:
            eway_no = m.group(1)
    
    # E-Way Date patterns
    date_patterns = [
        r'(\d{12})\s*[-]\s*(\d{2}[\.\/\:]\d{2}[\.\/\:]\d{4})',
        r'Validity.*?(\d{2}[\.\/\:]\d{2}[\.\/\:]\d{4})',
    ]
    
    for pattern in date_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            if len(match.groups()) >= 2:
                eway_date = match.group(2).replace(':', '.').replace('/', '.')
            else:
                eway_date = match.group(1).replace(':', '.').replace('/', '.')
            break
    
    logger.info(f"[E-Way Tesseract] No: {eway_no}, Date: {eway_date}")
    return eway_no, eway_date


# -------------------------
# Weight Extraction (Tesseract + EasyOCR)
# -------------------------
def extract_weight_tesseract(page_image: Image.Image) -> Optional[str]:
    """
    Extract Actual Weight (Qty in MT) using Tesseract with anchor-based cropping.
    """
    img_cv = cv2.cvtColor(np.array(page_image), cv2.COLOR_RGB2BGR)
    height, width = img_cv.shape[:2]
    
    # Crop region: Product table area (mid section)
    crop_y1, crop_y2 = int(height * 0.45), int(height * 0.70)
    crop_x1, crop_x2 = int(width * 0.45), int(width * 0.75)
    
    roi = img_cv[crop_y1:crop_y2, crop_x1:crop_x2]
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    
    # Try different preprocessing
    _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    text = pytesseract.image_to_string(thresh, config='--psm 6')
    
    # Look for weight patterns
    patterns = [
        r'Qty\s*(?:in)?\s*MT\s*[:\s]*([0-9,]+\.?\d*)',
        r'([0-9]+\.[0-9]{3})\s*(?:MT)?',  # Format: 3819.050
        r'([0-9,]+\.[0-9]{2,})',
    ]
    
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            weight = match.group(1).replace(',', '')
            try:
                float(weight)
                logger.info(f"[Weight Tesseract] Found: {weight}")
                return weight
            except:
                pass
    
    # Fallback: EasyOCR
    reader = _get_easyocr_reader()
    if reader:
        try:
            results = reader.readtext(roi)
            for (bbox, txt, prob) in results:
                txt_clean = txt.replace(" ", "").replace(",", ".")
                m = re.search(r'(\d+\.\d{2,})', txt_clean)
                if m:
                    logger.info(f"[Weight EasyOCR] Found: {m.group(1)}")
                    return m.group(1)
        except Exception as e:
            logger.warning(f"EasyOCR weight extraction failed: {e}")
    
    return None


# -------------------------
# Consignee Extraction (Tesseract with Bend-Crop)
# -------------------------
def get_header_points(image_cv):
    """Find points along the 'Recipient / Consignee' header to detect curvature."""
    data = pytesseract.image_to_data(image_cv, config='--psm 6', output_type=pytesseract.Output.DICT)
    points = []
    
    for i in range(len(data['text'])):
        text = data['text'][i].lower().strip()
        if not text: continue
            
        if 'recip' in text or 'consign' in text:
            if data['conf'][i] > 25:
                points.append({
                    'x': data['left'][i] + data['width'][i] // 2,
                    'y': data['top'][i] + data['height'][i] // 2,
                    'left': data['left'][i],
                    'right': data['left'][i] + data['width'][i],
                    'conf': data['conf'][i]
                })
    
    if not points:
        return None
        
    avg_y = np.median([p['y'] for p in points])
    line_points = [p for p in points if abs(p['y'] - avg_y) < 25]
    
    return sorted(line_points, key=lambda p: p['x']) if line_points else None


def clean_trailing_noise(text):
    """Strip noise from extracted name."""
    if not text:
        return text
    text = text.strip()
    text = re.sub(r'^[\s!@#$%^&*()`~_+\-={}[\]:";\'<>,.?|]+', '', text)
    text = re.sub(r'[\s!@#$%^&*()`~_+\-={}[\]:";\'<>,.?|]+$', '', text)
    if len(text) > 3:
        text = re.sub(r'\s+.$', '', text).strip()
    return text.strip()


def extract_consignee_tesseract(page_image: Image.Image) -> Optional[str]:
    """
    Extract Consignee name using Tesseract with header detection.
    """
    img_cv = cv2.cvtColor(np.array(page_image), cv2.COLOR_RGB2BGR)
    height, width = img_cv.shape[:2]
    
    # Search area: upper right quadrant
    search_y1, search_y2 = int(height * 0.10), int(height * 0.40)
    search_x1, search_x2 = int(width * 0.45), int(width * 0.98)
    search_area = img_cv[search_y1:search_y2, search_x1:search_x2]
    
    header_points = get_header_points(search_area)
    
    if header_points:
        # Crop below the header
        hw = header_points[-1]['right'] - header_points[0]['left']
        crop_x1 = max(0, header_points[0]['left'] - int(hw * 0.1))
        crop_x2 = min(search_area.shape[1], header_points[-1]['right'] + int(hw * 2))
        
        header_y = int(np.mean([p['y'] for p in header_points]))
        crop_y1 = header_y + 10
        crop_y2 = min(search_area.shape[0], header_y + 80)
        
        precision_crop = search_area[crop_y1:crop_y2, crop_x1:crop_x2]
        
        if precision_crop.size > 0:
            gray = cv2.cvtColor(precision_crop, cv2.COLOR_BGR2GRAY)
            _, thresh = cv2.threshold(gray, 150, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            text = pytesseract.image_to_string(thresh, config='--psm 6').strip()
            lines = [l.strip() for l in text.split('\n') if l.strip()]
            if lines:
                consignee = clean_trailing_noise(lines[0])
                logger.info(f"[Consignee Tesseract] Found: {consignee}")
                return consignee
    
    # Fallback: simple regex on full area
    gray = cv2.cvtColor(search_area, cv2.COLOR_BGR2GRAY)
    text = pytesseract.image_to_string(gray, config='--psm 6')
    
    # Look for company patterns
    lines = [l.strip() for l in text.split('\n') if l.strip()]
    for line in lines:
        if re.search(r'(PVT|LTD|LIMITED|COMPANY|INDUSTRIES|FOUNDATIONS)', line, re.IGNORECASE):
            consignee = clean_trailing_noise(line)
            logger.info(f"[Consignee Tesseract Fallback] Found: {consignee}")
            return consignee
    
    return None


# -------------------------
# Delivery Address Extraction (Tesseract)
# -------------------------
def is_india_line(text):
    """Check if line is the 'INDIA' stop marker."""
    text_clean = re.sub(r'[^A-Z0-9]', '', text.upper())
    if SequenceMatcher(None, text_clean, "INDIA").ratio() > 0.7:
        return True
    variants = ["INDIA", "lNDIA", "INDlA", "lNDlA", "1NDIA"]
    return any(v in text_clean for v in variants)


def extract_delivery_address_tesseract(page_image: Image.Image) -> Optional[str]:
    """
    Extract Delivery Address using Tesseract with INDIA stop logic.
    """
    img_cv = cv2.cvtColor(np.array(page_image), cv2.COLOR_RGB2BGR)
    height, width = img_cv.shape[:2]
    
    # Search area: Consignee section
    search_y1, search_y2 = int(height * 0.10), int(height * 0.45)
    search_x1, search_x2 = int(width * 0.45), int(width * 0.98)
    search_area = img_cv[search_y1:search_y2, search_x1:search_x2]
    
    gray = cv2.cvtColor(search_area, cv2.COLOR_BGR2GRAY)
    text = pytesseract.image_to_string(gray, config='--psm 6')
    
    lines = [l.strip() for l in text.split('\n') if l.strip()]
    
    # Find consignee header and collect address lines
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
            if is_india_line(line):
                address_lines.append("INDIA")
                break
            
            # Clean line
            clean_line = re.sub(r'\s*[;|!\\/]+$', '', line).strip()
            if clean_line:
                address_lines.append(clean_line)
            
            if len(address_lines) >= 6:
                break
    
    if address_lines:
        # Skip first line (company name) and join rest
        if len(address_lines) > 1:
            result = ", ".join(address_lines[1:])
        else:
            result = address_lines[0]
        logger.info(f"[Address Tesseract] Found: {result[:50]}...")
        return result
    
    return None
