import sys
import os
sys.path.insert(0, os.getcwd())

from engine.extractors.client6_format6 import extract_branch, extract_invoice_date, extract_consignor, extract_invoice_number, extract_destination, extract_vehicle_no, extract_consignee

with open('engine/extractors/docai_page_text_debug.txt', 'r', encoding='utf-8') as f:
    text = f.read()

# Select the last page text
pages = text.split('=== PAGE 1 TEXT ===')
last_page = pages[-1]
import logging
logging.basicConfig(level=logging.INFO)

print('Destination:', extract_destination(last_page))
print('Consignee:', extract_consignee(last_page))

