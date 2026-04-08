import sys, os, re
from engine.extractors.client6_format6 import extract_destination

with open('engine/extractors/docai_page_text_debug.txt', 'r', encoding='utf-8') as f:
    content = f.read()

for block in content.split('FILE: '):
    if not block.strip(): continue
    if 'CHENNAI-068-ANNA NAGAR' in block:
        fname = block.split('\n')[0].strip()
        text_start = block.find('=== PAGE 1 TEXT ===')
        text = block[text_start + len('=== PAGE 1 TEXT ===\n'):].strip()
        if text.startswith("'") and text.endswith("'"):
            text = text[1:-1]
        text = text.replace('\\n', '\n')
        print(f'FILE: {fname}')
        
        lines = text.splitlines()
        for i, line in enumerate(lines):
            if 'Place of Supply' in line or 'CHENNAI' in line or '(E)' in line:
                print(f'{i}: {line}')

        res = extract_destination(text)
        print('Extracted:', res)
        print('---')
