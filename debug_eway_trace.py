"""
Debug script to trace E-Way Bill/Expiry extraction step-by-step.
Run from the project root:
  python debug_eway_trace.py
"""
import re

# ---- Paste the DocAI text from debug_text.txt ----
text = open("debug_text.txt", "r", encoding="utf-8").read()

print("=" * 60)
print("RAW TEXT (first 10 lines):")
for i, line in enumerate(text.splitlines()[:15], 1):
    print(f"  [{i:02d}] {repr(line)}")

print()

# ---- Helpers (mirrored from client3_format3.py) ----
def _normalize_ocr_smudge(t):
    ocr_fixes = {
        'O': '0', 'o': '0', 'I': '1', 'l': '1', 'L': '1', '|': '1',
        'S': '5', 's': '5', 'Z': '2', 'z': '2', 'B': '8', 'g': '9',
        'q': '9', 'D': '0', 'i': '1',
    }
    return ''.join(ocr_fixes.get(c, c) for c in t)

def _looks_like_datetime(num):
    if len(num) != 12:
        return False
    try:
        d = int(num[0:2]); m = int(num[2:4]); y = int(num[4:8])
        h = int(num[8:10]); mn = int(num[10:12])
        if 1<=d<=31 and 1<=m<=12 and 2020<=y<=2030 and 0<=h<=23 and 0<=mn<=59:
            return True
    except: pass
    try:
        m = int(num[0:2]); d = int(num[2:4]); y = int(num[4:8])
        h = int(num[8:10]); mn = int(num[10:12])
        if 1<=m<=12 and 1<=d<=31 and 2020<=y<=2030 and 0<=h<=23 and 0<=mn<=59:
            return True
    except: pass
    try:
        y = int(num[0:4]); m = int(num[4:6]); d = int(num[6:8])
        h = int(num[8:10]); s = int(num[10:12])
        if 2020<=y<=2030 and 1<=m<=12 and 1<=d<=31 and 0<=h<=23 and 0<=s<=59:
            return True
    except: pass
    if any(yr in num for yr in ['2025','2024','2023','2026','2020']): return True
    if len(set(num)) <= 3: return True
    sequential = sum(1 for i in range(len(num)-1) if abs(int(num[i])-int(num[i+1]))<=1)
    if sequential >= 8: return True
    try:
        h = int(num[8:10]); m2 = int(num[10:12])
        if 0<=h<=23 and 0<=m2<=59 and num[4:8].startswith('202'): return True
    except: pass
    return False

# ---- Strategy 1: Pattern-based ----
print("=" * 60)
print("STRATEGY 1: Pattern matching")
patterns = [
    ('EWB+No flexible', re.compile(r'E[\s.\-_,|]*W[\s.\-_,|]*B[\s.\-_,|]*(?:No|Number|N[\s.]*o)?\.?\s*[:\-]?\s*([0-9OIlSs|\s]{12,})', re.IGNORECASE)),
    ('EWayBill flexible', re.compile(r'E[\s.\-_,|]*W[\s.\-_,|]*A[\s.\-_,|]*Y[\s.\-_,|]*B[\s.\-_,|]*I[\s.\-_,|]*L[\s.\-_,|]*L\s*(?:No|Number|N[\s.]*o)?\.?\s*[:\-]?\s*([0-9OIlSs|\s]{12,})', re.IGNORECASE)),
    ('EWay flexible', re.compile(r'E[\s.\-_,|]*W[\s.\-_,|]*A[\s.\-_,|]*Y\s*(?:No|Number)?\.?\s*[:\-]?\s*([0-9OIlSs|\s]{12,})', re.IGNORECASE)),
    ('EWB No strict', re.compile(r'EWB\s*No\.?\s*[:\-]?\s*([0-9\s]{12,})', re.IGNORECASE)),
    ('EWB No/Number', re.compile(r'E[\s\-]*W[\s\-]*B\s*(?:No|Number)\.?\s*[:\-]?\s*([0-9\s]{12,})', re.IGNORECASE)),
    ('EWay Bill', re.compile(r'E[\s\-]*Way\s*Bill\s*(?:No|Number)?\.?\s*[:\-]?\s*([0-9\s]{12,})', re.IGNORECASE)),
]

for name, pat in patterns:
    m = pat.search(text)
    if m:
        raw = m.group(1)
        print(f"\n  [MATCH] {name}")
        print(f"    raw capture: {repr(raw[:60])}")
        # direct 12-digit
        dm = re.search(r'([0-9]{12})(?:\b|\s|$)', raw)
        if dm:
            cand = dm.group(1)
            dt = _looks_like_datetime(cand)
            div = len(set(cand)) > 3
            print(f"    direct_match: {cand} | datetime={dt} | diverse={div}")
        else:
            print(f"    direct_match: None")
        # normalized seq
        norm = _normalize_ocr_smudge(raw)
        sm = re.search(r'([0-9]{12})', norm)
        if sm:
            cand = sm.group(1)
            dt = _looks_like_datetime(cand)
            div = len(set(cand)) > 3
            print(f"    normalized seq: {cand} | datetime={dt} | diverse={div}")
    else:
        print(f"  [NO MATCH] {name}")

# ---- Strategy 2: Line-by-line ----
print("\n" + "=" * 60)
print("STRATEGY 2: Line-by-line keyword scan")
lines = text.splitlines()
for i, line in enumerate(lines):
    if re.search(r'(?:E-?Way|EWB)\s*(?:No|Number)?', line, re.IGNORECASE):
        print(f"\n  Line {i}: {repr(line)}")
        # same line 12-digit
        m = re.search(r'\b([0-9]{12})\b', line)
        if m:
            cand = m.group(1)
            print(f"    same_line \b match: {cand} | datetime={_looks_like_datetime(cand)}")
        else:
            print(f"    same_line \b match: None")
        # cleaned line
        clean = re.sub(r'[^0-9]', '', line)
        print(f"    cleaned digits: '{clean}' len={len(clean)}")
        for j in range(len(clean)-11):
            cand = clean[j:j+12]
            dt = _looks_like_datetime(cand)
            div = len(set(cand)) > 3
            print(f"    seq [{j}]: {cand} | datetime={dt} | diverse={div}")

# ---- Strategy 4: Fallback ----
print("\n" + "=" * 60)
print("STRATEGY 4: Global 12-digit search")
all12 = re.findall(r'\b([0-9]{12})\b', text)
print(f"  All 12-digit \\b matches: {all12}")
for num in all12:
    print(f"    {num}: datetime={_looks_like_datetime(num)}, diverse={len(set(num))>3}, starts_with2={num[0]=='2'}")

# ---- Expiry ----
print("\n" + "=" * 60)
print("EXPIRY EXTRACTION TEST")
datetime_pat = r'([0-9OIlSs]{1,2}[./-][0-9OIlSs]{1,2}[./-][0-9OIlSs]{2,4}\s+[0-9OIlSs]{1,2}:[0-9OIlSs]{2}(?::[0-9OIlSs]{2})?)'
ewb_exp_pat = r'E[\s.\-_,|]*W[\s.\-_,|]*B[\s.\-_,|]*(?:Exp|Expiry|Exp\.)[\s.\-_,|]*' + datetime_pat
m = re.search(ewb_exp_pat, text, re.IGNORECASE)
if m:
    print(f"  EWB Exp pattern match: {repr(m.group(1))}")
else:
    print("  EWB Exp pattern: NO MATCH")
    # show EWB lines
    for line in lines:
        if re.search(r'E[\s.\-]*W[\s.\-]*B', line, re.IGNORECASE):
            print(f"  EWB line: {repr(line)}")
            dm = re.search(datetime_pat, line)
            print(f"    datetime in line: {dm.group(1) if dm else 'None'}")
