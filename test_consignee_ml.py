import re

def extract_consignee(text):
    # Strategy 1 (Current)
    m = re.search(r'Sold\s*To\s*Party.*?Name\s*:\s*(.*?)(?=\s*Address\b)', text, re.IGNORECASE | re.DOTALL)
    if m: 
        val = m.group(1).strip()
        print(f"VAL: {repr(val)}")
        return " ".join([l.strip().rstrip(',') for l in val.splitlines() if l.strip()])
    return None

text = '''
Sold To Party: 12345
Name:
MAHALAKSHMI ENTERPRISES
TAMARAIPAKKAM
Address: NO.33 MAIN ROAD
'''

print(f"RESULT: {extract_consignee(text)}")
