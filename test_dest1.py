import sys, os, re
from engine.extractors.client6_format6 import extract_destination

with open('engine/extractors/docai_page_text_debug.txt', 'r', encoding='utf-8') as f:
    content = f.read()

for block in content.split('FILE: '):
    if not block.strip(): continue
    
    fname = block.split('\n')[0].strip()
    text_start = block.find('=== PAGE 1 TEXT ===')
    if text_start == -1: continue
    
    text = block[text_start + len('=== PAGE 1 TEXT ===\n'):].strip()
    if text.startswith("'") and text.endswith("'"):
        text = text[1:-1]
    text = text.replace('\\n', '\n')
    
    res = extract_destination(text)
    if res and 'DIST' in res.upper():
        print(f'FOUND DIST IN: {fname}')
        print(f'Extracted: {res}')
        print('---')
