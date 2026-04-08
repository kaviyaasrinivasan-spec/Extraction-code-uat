import sys
import os
sys.path.insert(0, os.getcwd())

from engine.extractors.client6_format6 import extract_consignor

with open('engine/extractors/docai_page_text_debug.txt', 'r', encoding='utf-8') as f:
    text = f.read()

pages = text.split('=== PAGE 1 TEXT ===')
for i, page in enumerate(pages[1:]):
    print(f'Page {i}: {extract_consignor(page)}')
