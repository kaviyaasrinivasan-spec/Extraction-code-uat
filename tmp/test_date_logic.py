import re

def _looks_like_datetime(s: str, context: str = "") -> bool:
    if not s or not isinstance(s, str): return False
    s = s.strip()
    # Reject 8-digit years (e.g. 20242025)
    if len(s) == 8 and s.startswith(('20', '19')):
        return True
    
    # Generic keyword context check: if nearby words say date/exp/valid, it is a date
    if context:
        ctx_lower = context.lower()
        if any(kw in ctx_lower for kw in ["exp", "val", "until", "date", "time", "year", "valid"]):
            # Further check: are there digits near this keyword? 
            # If so, the candidate is suspicious.
            return True

    # Check for 8-digit data window: DDMMYYYY or MMDDYYYY
    for i in range(len(s) - 7):
        win8 = s[i:i+8]
        try:
            # Case 1: DDMMYYYY or MMDDYYYY
            d, m, y = int(win8[0:2]), int(win8[2:4]), int(win8[4:8])
            if 2010 <= y <= 2035 and ((1 <= d <= 31 and 1 <= m <= 12) or (1 <= d <= 12 and 1 <= m <= 31)):
                return True
            # Case 2: YYYYMMDD
            y, m, d = int(win8[0:4]), int(win8[4:6]), int(win8[6:8])
            if 2010 <= y <= 2035 and 1 <= m <= 12 and 1 <= d <= 31:
                return True
        except ValueError: continue

    # Reject numbers containing common year fragments (common OCR error to stick the year onto the EWB)
    if any(yr in s for yr in ["2024", "2025", "2026", "2016"]):
        return True

    # Repetitive sequences (e.g. 1111111111)
    if len(s) >= 10 and len(set(s)) <= 2:
        return True

    return False

test_cases = [
    ("142364830773", "EWB No, 142364830773"),
    ("090320162350", "Valid Upto: 09-03-2016 23:50"),
    ("142364830773", ""),
]

for s, ctx in test_cases:
    print(f"'{s}' with context '{ctx}' -> { _looks_like_datetime(s, ctx)}")
