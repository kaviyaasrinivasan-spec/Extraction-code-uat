# engine/extractors/client6_format6.py
# -------------------------------------------------------------
# Client 6 - Format 6 Extractor (UltraTech / Zuari Cement)
# Architecture: Google Document AI
# -------------------------------------------------------------

import os
import sys
import re
import json
import logging
import mimetypes
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta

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

# Add project root to path for imports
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

def get_page_text(document: documentai.Document, page_index: int) -> str:
    """Extract text for a specific page."""
    page = document.pages[page_index]
    text_segments = page.layout.text_anchor.text_segments
    full_text = document.text
    page_text = ""
    for segment in text_segments:
        start_index = int(segment.start_index)
        end_index = int(segment.end_index)
        page_text += full_text[start_index:end_index]
    return page_text

# -------------------------
# Individual Field Extractors (Regex-based on page text)
# -------------------------

def extract_branch(text: str) -> Optional[str]:
    """Extract Unit/Branch name from header address or dedicated labels."""
    # 1. UltraTech Pattern: Unit/Depot-Address: ARAKONAM...
    m = re.search(r'Unit/Depot-Address:([A-Z\s,]+)', text, re.IGNORECASE)
    if m:
        return m.group(1).split(',')[0].strip()

    # 2. Zuari Pattern: No.516 A, Dr. Ambedkar Street, Athipattu, North Chennai...
    # Zuari address is usually in the top header
    lines = text.splitlines()[:15]
    for line in lines:
        if "Street" in line and "," in line:
            parts = [p.strip() for p in line.split(',')]
            for part in parts:
                if "ATHIPATTU" in part.upper():
                    return "Athipattu"
            if len(parts) >= 3:
                return parts[2]

    # Quick fallback check for "ATHIPATTU" anywhere in top lines
    for line in text.splitlines()[:20]:
        if "ATHIPATTU" in line.upper():
            return "Athipattu"
                
    # 3. Fallback: Search for "Place of Business" which often contains the branch
    m = re.search(r'Place\s*of\s*Business\s*[:\s]*([A-Z\s]+)', text, re.IGNORECASE)
    if m:
        business_unit = m.group(1).strip()
        if not business_unit.upper().startswith("EWB"):
            # "CHENNAI GRINDING UNIT" -> extraction "CHENNAI"
            return business_unit.split()[0]

    return "Athipattu"

def extract_invoice_number(text: str) -> Optional[str]:
    """
    Extract the DELIVERY NUMBER (called 'Invoice No' in output) from Zuari invoices.
    In Zuari PDFs the label is 'Delivery No.' but user maps it to 'Invoice No' field.
    The value always starts with 415 (10 digits total): e.g. 4153390168
    
    In the Zuari OCR text structure, the label block comes first, then values.
    The Delivery No value appears as a 10-digit number starting with 415.
    """
    lines = text.splitlines()
    
    # 1. PRIMARY: Find 'Delivery No' label then look for the 415-series value nearby
    for i, line in enumerate(lines):
        if re.search(r'Delivery\s*No', line, re.IGNORECASE):
            # Search the next 20 lines for a value starting with 415
            for j in range(i + 1, min(i + 25, len(lines))):
                val_line = lines[j].strip().lstrip(': ')
                m = re.match(r'(415\d{7})\b', val_line)
                if m: return m.group(1)
                # Stop if we've clearly passed the value block
                if re.match(r'^(Place|District|Material|HSN|Mode|Transporter|Truck|Order Type)', val_line, re.IGNORECASE):
                    break
            break

    # 2. FALLBACK: Search entire text for any 10-digit 415-series number
    m = re.search(r'\b(415\d{7})\b', text)
    if m: return m.group(1)

    return None

def extract_invoice_date(text: str) -> Optional[str]:
    """Extract Invoice Date."""
    # Zuari & General: Look for DD.MM.YYYY or DD-MM-YYYY or DD/MM/YYYY
    # We prioritize dates near the "Invoice" label
    patterns = [
        r'Invoice.*?(\d{2}[.\-/]\d{2}[.\-/]\d{4})',
        r'Date.*?(\d{2}[.\-/]\d{2}[.\-/]\d{4})',
        r'(\d{2}[.\-/]\d{2}[.\-/]\d{4})'
    ]
    
    for pattern in patterns:
        m = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
        if m:
            date_str = m.group(1).replace('-', '.').replace('/', '.')
            return date_str
            
    return None

def extract_vehicle_no(text: str) -> Optional[str]:
    """Extract Vehicle Number from Truck No. label in Zuari invoices."""
    plate_pattern = r'([A-Z]{2}[\s\-]*[0-9]{1,2}[\s\-]*[A-Z]{1,3}[\s\-]*[0-9]{4})'
    
    # 1. PRIMARY: Find 'Truck No.' label and take the VERY NEXT colon-value line
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if re.search(r'Truck\s*No', line, re.IGNORECASE):
            for j in range(i + 1, min(i + 10, len(lines))):
                candidate = lines[j].strip().lstrip(': ')
                m = re.match(plate_pattern, candidate, re.IGNORECASE)
                if m:
                    return re.sub(r'[^A-Z0-9]', '', m.group(1).upper())
            break
    
    # 2. FALLBACK: Generic search near 'Truck No' or 'Vehicle' labels
    m = re.search(rf'(?:Truck\s*No|Vehicle).*?{plate_pattern}', text, re.IGNORECASE | re.DOTALL)
    if m:
        return re.sub(r'[^A-Z0-9]', '', m.group(1).upper())

    # 3. LAST RESORT: Find any plate anywhere
    m = re.search(plate_pattern, text, re.IGNORECASE)
    return re.sub(r'[^A-Z0-9]', '', m.group(0).upper()) if m else None

def extract_eway_bill(text: str) -> Optional[str]:
    """Extract 12-digit E-Way Bill Number."""
    m = re.search(r'(?:EWB|E-Way\s*Bill|E-Waybill)\s*(?:No\.?)?[:\s]*(\d{12})', text, re.IGNORECASE)
    return m.group(1) if m else None

def extract_eway_valid_upto(text: str) -> Optional[str]:
    """Extract E-Way Bill Validity."""
    m = re.search(r'EWB\s*Exp\.?\s*(\d{2}-\d{2}-\d{4}\s\d{2}:\d{2}:\d{2})', text, re.IGNORECASE)
    return m.group(1) if m else None

def extract_destination(text: str) -> Optional[str]:
    """Extract destination from Place of Supply."""
    if not text:
        return None

    lines = text.splitlines()

    # ---------------------------------------------------------------
    # STRATEGY 1: Same-line value  e.g. "Place of Supply : VELLORE"
    # ---------------------------------------------------------------
    for i, line in enumerate(lines):
        if re.search(r'Place\s*of\s*Supply', line, re.IGNORECASE):
            after = re.split(r'Place\s*of\s*Supply\s*[:\-]+', line, flags=re.IGNORECASE)
            if len(after) > 1:
                value_part = re.split(r'\s{3,}', after[1])[0].strip(" :-/,")
                if len(value_part) >= 2 and any(c.isalpha() for c in value_part):
                    dest_lines = [value_part]
                    # Check next 3 lines for continuations
                    for k in range(i + 1, min(i + 4, len(lines))):
                        nxt = lines[k].strip()
                        if not nxt or nxt.startswith(':'): continue
                        if re.match(r'^(District|distrcit|Material|Order|Place|HSN|Mode|Transporter|Truck|State|Invoice|Delivery|EWB|E-Way|EWay)', nxt, re.IGNORECASE):
                            break
                        if re.match(r'^\d+$', nxt): continue
                        if re.search(r'\d{6}-\d{4}/\d+', nxt): break  # Break on material code like 120246-1009/53
                        if re.search(r'OPC/Bulk|PPC/Bag', nxt, re.IGNORECASE): break # skip long ID numbers
                        if len(dest_lines) >= 2: break # Strict max 2 lines rule
                        dest_lines.append(nxt)
                    
                    candidate = " ".join(dest_lines)
                    logger.info(f"[DEST] Strategy 1 hit: '{candidate}'")
                    return _clean_dest(candidate)
            break

    # ---------------------------------------------------------------
    # STRATEGY 2: Find the FIRST valid text value in the colon-block
    #
    # DocAI outputs all labels first, then values prefixed with ':'.
    # We find the 'Place of Supply' label, then scan the following lines
    # for colon-values. We ignore purely numeric IDs, F-series invoices,
    # and dates. The first text-heavy value is the Place of Supply!
    # ---------------------------------------------------------------
    pos_found = False
    pos_idx = -1
    for i, line in enumerate(lines):
        if re.search(r'Place\s*of\s*Supply', line, re.IGNORECASE):
            pos_found = True
            pos_idx = i
            break

    if pos_found:
        dest_lines = []
        for j in range(pos_idx + 1, min(pos_idx + 25, len(lines))):
            raw_line = lines[j].strip()
            candidate = raw_line.lstrip(':. ')
            if not candidate: continue
            
            # 1. Skip labels that appear mixed in the value block
            label_stops = {'material', 'hsn', 'quantity', 'mode', 'transporter',
                           'truck', 'place of business', 'state', 'week', 'incoterm', 'order type', 'district', 'ewb', 'e-way', 'eway'}
            if any(candidate.lower().startswith(s) for s in label_stops):
                continue
                
            # 2. Skip district values like '604 (KANCHEEPURAM)'
            if re.match(r'^\d{3}\s*\(', candidate): continue
            
            # 3. Skip pure numeric IDs (Delivery No, Order No, Order Type)
            if re.match(r'^\d+$', candidate): continue
            
            # 4. Skip date values and fractional values
            if re.match(r'^\d+[./\-]\d+', candidate): continue
            
            # 5. Skip F-series invoice numbers (e.g. F22533068915)
            if re.match(r'^[A-Z]\d{10,}', candidate): continue
            
            # 6. If it has letters, this is the Place of Supply value!
            if any(c.isalpha() for c in candidate):
                dest_lines.append(candidate)
                
                # Check the next up to 3 lines for a valid continuation (e.g. `(E)` separated by scanned numeric IDs)
                for k in range(j + 1, min(j + 4, len(lines))):
                    nxt_raw = lines[k].strip()
                    nxt = nxt_raw.lstrip(':. ')
                    if not nxt: continue
                        
                    # Skip noise pure numbers
                    if re.match(r'^\d+$', nxt): continue
                        
                    # Accept specific known continuation cases
                    if re.match(r'^NO[\.\-]+\d+', nxt, re.IGNORECASE):
                        if len(dest_lines) < 2: dest_lines.append(nxt)
                        continue
                        
                    # Accept text that has characters
                    if any(c.isalpha() for c in nxt):
                        if any(nxt.lower().startswith(s) for s in label_stops): break
                        if re.match(r'^\d', nxt): break # stop if starts with number like an unrelated field value
                        
                        # Check if it's the next formal value (started with colon)
                        if nxt_raw.startswith(':') and k > j + 1:
                            break
                            
                        if len(dest_lines) < 2:
                            dest_lines.append(nxt)
                        break

                candidate_full = " ".join(dest_lines)
                logger.info(f"[DEST] Strategy 2 hit: {candidate_full}")
                return _clean_dest(candidate_full)

    # ---------------------------------------------------------------
    # STRATEGY 3: Bracket fallback e.g. "605 (VELLORE)"
    # ---------------------------------------------------------------
    m_fb = re.search(r'(?:District|Destination|Supply)\s*[:\s]*\d*\s*\(([A-Z\s]{3,})\)', text, re.IGNORECASE)
    if m_fb:
        logger.info(f"[DEST] Strategy 3 hit: '{m_fb.group(1).strip()}'")
        return _clean_dest(m_fb.group(1).strip())

    logger.warning("[DEST] All strategies failed - returning None")
    return None




def _clean_dest(value: str) -> Optional[str]:
    """Clean and validate a destination value."""
    # Chop off 'district' or 'distrcit' and anything that follows it if DocAI joined them
    result = re.sub(r'(?i)\b(?:district|distrcit)\b.*', '', value)
    
    result = result.replace(',', ' ')
    result = re.sub(r'\b(District|Place|Supply|Destination|Name|Address)\b', '', result, flags=re.IGNORECASE)
    words = []
    for w in result.split():
        if "NO" in w.upper() or "(" in w or not (re.search(r'\d{7,}', w) or re.search(r'\d{6,}/\d{2}', w)):
            words.append(w)
    result = " ".join(words)
    
    # NEW FIX: Strip dot (.) as well as other punctuation from start/end
    result = re.sub(r'\s+', ' ', result).strip(" .:-/,")
    
    # Fix NO prefix format: Ensure it's ALWAYS NO.-<number>
    result = re.sub(r'(?i)\bNO[.\-\s]*(\d+)', r'NO.-\1', result)
    
    return result if len(result) >= 3 else None


def extract_actual_weight(text: str) -> Optional[str]:
    """Extract Actual Weight (MT)."""
    # 1. Zuari Pattern: Quantity : 39.340
    # Look for the Quantity label and extract the numeric value with 3 decimal places
    m = re.search(r'Quantity\s*[:\s]*([\d,]+\.\d{3})', text, re.IGNORECASE)
    if m: return m.group(1).replace(',', '')

    # 2. UltraTech pattern
    m = re.search(r'Quantity\s*\n\s*UOM\s*\n\s*Basic\s*Price\s*\n\s*([\d,]+\.\d{3})\s*\n\s*MT', text, re.IGNORECASE | re.DOTALL)
    if m: return m.group(1).replace(',', '')
    
    # 3. Generic fallback
    m = re.search(r'(\d+\.\d{3})\s*(?:MT|Ton)', text, re.IGNORECASE)
    return m.group(1) if m else None

def extract_consignee(text: str) -> Optional[str]:
    """Extract Consignee Name from Sold To Party or Ship To Party."""
    # 1. Target the Sold-To block specifically as per user request
    # Capture everything between 'Name:' and 'Address:'
    m = re.search(r'Sold\s*To\s*Party.*?Name\s*:\s*(.*?)(?=\s*Address\s*:)', text, re.IGNORECASE | re.DOTALL)
    if m: 
        val = m.group(1).strip()
        return " ".join([l.strip().rstrip(',') for l in val.splitlines() if l.strip()])

    # 2. Fallback to Ship-To block
    m = re.search(r'Ship\s*To\s*Party.*?Name\s*:\s*(.*?)(?=\s*Address\s*:)', text, re.IGNORECASE | re.DOTALL)
    if m: 
        val = m.group(1).strip()
        return " ".join([l.strip().rstrip(',') for l in val.splitlines() if l.strip()])

    # 3. Fallback for Delivery Challan format (DocAI scramble workaround)
    # Extracts everything between the FIRST GSTIN and the first Address.
    # This captures multiline names even if DocAI places them before the 'Name:' label
    header_block = "\n".join(text.splitlines()[:25])
    m = re.search(r'GSTIN[\w\s/]*ID\s*:\s*[:\-]*\s*[A-Z0-9]+([\s\S]*?)(?=\s*Address\s*:)', header_block, re.IGNORECASE)
    if m:
        raw_val = m.group(1)
        raw_val = re.sub(r'\bName\b\s*:?', '', raw_val, flags=re.IGNORECASE)
        # Only accept if it looks like a consignee (not just numbers/empty)
        if any(c.isalpha() for c in raw_val):
            val = " ".join([l.strip().lstrip(':').strip() for l in raw_val.splitlines() if l.strip()])
            if len(val) > 4:
                return val
            
    # Fallback to older Delivery Challan format
    m = re.search(r'DELIVERY\s*TO[\s\S]*?\n\s*Name\s*:\s*(.*?)(?=\s*Address\s*:)', text, re.IGNORECASE | re.DOTALL)
    if m: 
        val = m.group(1).strip()
        return " ".join([l.strip().rstrip(',') for l in val.splitlines() if l.strip()])

    # 4. Line-by-line fallback (supports up to 2 lines for the name)
    lines = text.splitlines()[:40]
    for i, line in enumerate(lines):
        if re.search(r'^\s*Name\s*:', line, re.IGNORECASE):
            name_val = line.split(":", 1)[1].strip()
            name_parts = []
            if name_val:
                name_parts.append(name_val)
                
            # Peek at the next 1-2 lines for continuations before 'Address:'
            for j in range(i + 1, min(i + 3, len(lines))):
                nxt = lines[j].strip()
                if not nxt or re.match(r'^\s*Address\s*:', nxt, re.IGNORECASE):
                    break
                # If it's pure text without a colon, it's likely part of the multiline name
                if not nxt.startswith(':'):
                    name_parts.append(nxt)
                    
            full_name = " ".join(name_parts)
            if len(full_name) > 5:
                return full_name

    return None

def extract_delivery_address(text: str) -> Optional[str]:
    """Extract Delivery Address by intelligently parsing the block and ignoring interleaved labels (DocAI fix)."""
    if not text:
        return None
        
    start_pos = -1
    
    # We will search for Address inside the 'Sold To Party' block specifically.
    # To prevent grabbing the whole document, we bound it by the next major section (Ship To Party, Description, etc.)
    # or just a reasonable chunk of characters.
    
    block_text = ""
    # 1. Try Zuari Pattern (Sold To Party -> Address)
    m = re.search(r'Sold\s*To\s*Party(.*?)(?=\n\s*(?:Ship\s*To\s*Party|Description\s*of|Name\s*&\s*Address\s*of|Quantity|Total|$))', text, re.IGNORECASE | re.DOTALL)
    if m:
        block_text = m.group(1)
        m_addr = re.search(r'Address[^\n:.a-zA-Z]*[:\-]?\s*(.*)', block_text, re.IGNORECASE | re.DOTALL)
        if m_addr:
            block_text = m_addr.group(1)
            start_pos = 1
            
    # Fallback to Ship To Party if Sold To Party Address wasn't found
    if start_pos == -1:
        m = re.search(r'Ship\s*To\s*Party(.*?)(?=\n\s*(?:Description\s*of|Name\s*&\s*Address\s*of|Quantity|Total|$))', text, re.IGNORECASE | re.DOTALL)
        if m:
            block_text = m.group(1)
            m_addr = re.search(r'Address[^\n:.a-zA-Z]*[:\-]?\s*(.*)', block_text, re.IGNORECASE | re.DOTALL)
            if m_addr:
                block_text = m_addr.group(1)
                start_pos = 1

    # Fallback to UltraTech Pattern
    if start_pos == -1:
        m = re.search(r'(?:Name\s*(?:&|and)\s*Address\s*(?:of)?\s*(?:Delivery|Recipient|Buyer)|Delivery\s*Address)[^\n:.a-zA-Z]*[:\-]?\s*(.*)', text, re.IGNORECASE | re.DOTALL)
        if m:
            # For UltraTech, we bound it by the next major section directly
            m_bound = re.match(r'(.*?)(?=\n\s*(?:Description\s*of|Quantity|Total|$))', m.group(1), re.IGNORECASE | re.DOTALL)
            block_text = m_bound.group(1) if m_bound else m.group(1)[:1000]
            start_pos = 1
            
    # Last fallback: any Address
    if start_pos == -1:
        m_list = list(re.finditer(r'Address[^\n:.a-zA-Z]*[:\-]?\s*(.*)', text, re.IGNORECASE | re.DOTALL))
        if m_list:
            m_bound = re.match(r'(.*?)(?=\n\s*(?:Description\s*of|Quantity|Total|$))', m_list[-1].group(1), re.IGNORECASE | re.DOTALL)
            block_text = m_bound.group(1) if m_bound else m_list[-1].group(1)[:1000]
            start_pos = 1
            
    if start_pos == -1:
        return None
        
    lines = []
    found_pincode = False
    
    # Read through the block text line by line.
    for line in block_text.splitlines():
        line = line.strip()
        if not line:
            continue
            
        # SKIPPING labels instead of BREAKING. This solves DocAI column-shuffling (e.g. State: TAMIL NADU interrupting the address lines)
        if re.match(r'^(State|State\s*Code|Phone|Mob|Email|Ph\.|Ph\s*:|GSTIN|PAN|CIN|TIN|District|Place\s*of\s*Supply|Recipient|Name)', line, re.IGNORECASE):
            continue
            
        # Stop completely if we hit right-side document headers or other blocks
        if re.match(r'^(Description\s*of|Invoice|Reference|Order|Delivery\s*No)', line, re.IGNORECASE):
            break
            
        if re.search(r'(Recipient\s*PO|Recipient\s*Code|Name\s*:|Invoice\s*No|Order\s*No|Order\s*Type|Reference\s*No|Delivery\s*No)', line, re.IGNORECASE):
            break
            
        # SKIP orphaned date values or numeric strings that aren't pincodes
        is_date = re.search(r'\d{1,4}[./-]\d{1,2}[./-]\d{2,4}', line)
        is_pincode = re.search(r'\b\d{6}\b|\b\d{3}\s\d{3}\b', line.strip())
        
        has_alpha = re.search(r'[A-Za-z]', line)
        
        if is_date or (not has_alpha and not is_pincode):
             continue

        lines.append(line.strip(","))
        
        # Stop aggressively once we have appended a line containing the Pincode
        if is_pincode:
            found_pincode = True
            break
            
        # Safety limit to avoid runaway extraction
        if len(lines) > 12:
            break
            
    if not lines:
        return None

    address_block = ", ".join([l.strip() for l in lines if l.strip()])
    return address_block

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


def extract_gc_number(text: str) -> Optional[str]:
    """Extract Consignment No / G.C. No."""
    # Pattern 1: UltraTech Invoice (L.R.No/RR No.)
    m = re.search(r'L\.R\.No/RR\s*No\.?[:\s]*(\d{4,10})', text, re.IGNORECASE)
    if m: return m.group(1)
    
    # Pattern 2: KSS ROADWAYS G.C. Note (G.C.No.: 14658)
    m = re.search(r'G\.C\.No\.?[:\s]*(\d{4,10})', text, re.IGNORECASE)
    if m: return m.group(1)
    
    return None

def extract_consignor(text: str) -> str:
    """Identify Consignor (Manufacturer)."""
    upper = text.upper()
    if "ZUARI CEMENT" in upper: return "Zuari Cement Limited"
    if "ULTRATECH" in upper: return "UltraTech Cement Limited"
    return "UltraTech Cement Limited"

def extract_product_category(text: str) -> str:
    """Extract ContentName (OPC/PPC) dynamically."""
    # Look for OPC or PPC directly
    m = re.search(r'\b(OPC|PPC)\b', text, re.IGNORECASE)
    if m:
        return m.group(1).upper()
    return "UNKNOWN"

def extract_goods_type(text: str) -> str:
    """Extract Goods Type (Bag/Bulk) dynamically, prioritizing patterns like OPC/Bulk."""
    # 1. Target directly adjacent combinations used in these invoices (e.g. "OPC/Bulk", "PPC/bag")
    m = re.search(r'(?:OPC|PPC)[/\s\W]+(BULK|BAG|BAGS)\b', text, re.IGNORECASE)
    if m:
        # User screenshot showed "Bulk" and "bag". Returning Title case.
        val = m.group(1).title()
        return "Bag" if val == "Bags" else val
        
    # 2. Look for the standalone words "Bulk" or "Bag" anywhere in text
    m2 = re.search(r'\b(BULK|BAG|BAGS)\b', text, re.IGNORECASE)
    if m2:
        val = m2.group(1).title()
        return "Bag" if val == "Bags" else val
        
    return "Bag" # Safe default if missing


def _handle_athipattu_consignment(raw_data: Dict[str, Any]):
    """If branch is Athipattu, generate an auto-incrementing ConsignmentNo."""
    branch = raw_data.get("Branch", "")
    if branch and "ATHIPATTU" in branch.upper():
        counter_file = os.path.join(os.path.dirname(__file__), "athipattu_counter.json")
        start_no = 12301
        
        # Note: In a multi-worker environment, this would need a file lock.
        # However, the current worker (process_pending_docs.py) uses a lock file 
        # to ensure only one instance runs at a time.
        try:
            current_count = start_no
            if os.path.exists(counter_file):
                with open(counter_file, "r") as f:
                    data = json.load(f)
                    current_count = data.get("next_no", start_no)
            
            # Store current value in raw_data
            raw_data["ConsignmentNo"] = str(current_count)
            logger.info(f"Generated auto ConsignmentNo for Athipattu: {current_count}")
            
            # Update counter for next time
            with open(counter_file, "w") as f:
                json.dump({"next_no": current_count + 1}, f)
                
        except Exception as e:
            logger.error(f"Failed to handle Athipattu counter: {e}")

# -------------------------
# Main Logic
# -------------------------

def run(file_path: str) -> Dict[str, Any]:
    """
    Main Entry Point.
    Processes document and returns a flat dictionary of results.
    """
    mime_type, _ = mimetypes.guess_type(file_path)
    if not mime_type: mime_type = 'application/pdf'
    
    try:
        doc = process_document_docai(file_path, mime_type)
        logger.info(f"DocAI returned {len(doc.pages)} pages")
        
        raw_data = {
            "Consignor": "UltraTech Cement Limited",
            "GSTType": "Unregistered",
            "GST Type": "Unregistered",
            "DeliveryaddressState": None
        }
        
        for i, page in enumerate(doc.pages):
            page_text = get_page_text(doc, i)
            page_upper = page_text.upper()
            
            # === TEMP DEBUG: Write page text to file for inspection ===
            if i == 0:
                try:
                    import os
                    debug_path = os.path.join(os.path.dirname(__file__), "docai_page_text_debug.txt")
                    with open(debug_path, "a", encoding="utf-8") as dbf:
                        dbf.write(f"\n\n" + "="*60 + "\n")
                        dbf.write(f"FILE: {file_path}\n")
                        dbf.write(f"=== PAGE {i+1} TEXT ===\n")
                        dbf.write(repr(page_text[:5000]))
                except Exception as _de:
                    pass
            # === END TEMP DEBUG ===
            
            # === CLASSIFY PAGE ===
            # KSS GC page check FIRST (more specific - avoids misclassification)
            is_kss_gc = (
                ("KSS ROADWAYS" in page_upper or "CONSIGNMENT NOTE" in page_upper or "G.C.NO" in page_upper)
                and "TAX INVOICE" not in page_upper
                and "DELIVERY CHALLAN" not in page_upper  # Delivery Challans are Zuari docs, not GC notes
            )
            
            # Manufacturer invoice: must have TAX INVOICE or DELIVERY CHALLAN + ZUARI/ULTRATECH
            is_manufacturer_invoice = (
                not is_kss_gc and
                ("ULTRATECH" in page_upper or ("ZUARI" in page_upper and "ZUARI CEMENT LIMITED" in page_upper)) and 
                ("TAX INVOICE" in page_upper or "DELIVERY CHALLAN" in page_upper or "DELIVERY" in page_upper)
            )
            
            if is_kss_gc:
                logger.info(f"Page {i+1}: Classified as KSS Roadways G.C. Note")
                # Specifically extract GC Number from this page only
                gc_no = extract_gc_number(page_text)
                if gc_no:
                    raw_data["ConsignmentNo"] = gc_no
                    logger.info(f"Found G.C.No in KSS page: {gc_no}")
            
            elif is_manufacturer_invoice:
                logger.info(f"Page {i+1}: Classified as Manufacturer Invoice")
                # Extract fields
                branch = extract_branch(page_text)
                inv_date = extract_invoice_date(page_text)
                
                # Logic for E-Waybill ValidUpto (Date + 1 day)
                valid_upto = None
                if inv_date:
                    try:
                        # Handle Zuari format DD.MM.YYYY
                        d_obj = datetime.strptime(inv_date, "%d.%m.%Y")
                        next_day = d_obj + timedelta(days=1)
                        valid_upto = next_day.strftime("%d.%m.%Y")
                    except Exception as e:
                        logger.warning(f"Date calculation failed for {inv_date}: {e}")

                # Extract fields and update if they are not None
                new_data = {
                    "Branch": branch,
                    "Source": branch,
                    "Consignor": extract_consignor(page_text),
                    "Date": inv_date,
                    "Invoice Date": inv_date,
                    "E-Way Bill Date": inv_date,
                    "Invoice No": extract_invoice_number(page_text),
                    "Destination": extract_destination(page_text),
                    "Vehicle": extract_vehicle_no(page_text),
                    "EWayBillNo": extract_eway_bill(page_text),
                    "E-Way Bill NO": extract_eway_bill(page_text),
                    "E-WayBill ValidUpto": valid_upto,
                    "ContentName": extract_product_category(page_text),
                    "goods_type": extract_goods_type(page_text),
                    "Consignee": extract_consignee(page_text),
                    "Delivery Address": extract_delivery_address(page_text),
                    "DeliveryaddressState": extract_delivery_address_state(page_text),
                    "ActualWeight": extract_actual_weight(page_text)
                }
                
                # Careful update: only overwrite if NOT None
                for k, v in new_data.items():
                    if v is not None or k == "DeliveryaddressState":
                        raw_data[k] = v
                
                # Check for GC Number on invoice too
                gc = extract_gc_number(page_text)
                if gc and not raw_data.get("ConsignmentNo"):
                    raw_data["ConsignmentNo"] = gc
            
            elif "KSS ROADWAYS" in page_upper or "CONSIGNMENT NOTE" in page_upper:
                # Secondary KSS check (in case TAX INVOICE was present)
                logger.info(f"Page {i+1}: Classified as KSS Roadways G.C. Note (secondary)")
                gc_no = extract_gc_number(page_text)
                if gc_no:
                    raw_data["ConsignmentNo"] = gc_no
                    logger.info(f"Found G.C.No in KSS page: {gc_no}")
        
        # Data Transformation Integration
        try:
            from .data_transformation import transform_extracted_data
            t_res = transform_extracted_data(raw_data)
            if t_res["transformed"]:
                raw_data = t_res["data"]
        except:
            pass
            
        # Handle Athipattu specialized auto-generation for ConsignmentNo
        _handle_athipattu_consignment(raw_data)
            
        return raw_data

    except Exception as e:
        logger.error(f"Extraction failed: {e}")
        return {"error": str(e)}
