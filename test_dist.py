import re

cases = [
    "KANDAMANADI distrcit : 607 (VILUPPURAM)",
    "KANDAMANADI District : 607",
    "CHENNAI district xyz",
    "VELLORE DISTRCIT"
]

for val in cases:
    # Sub case insensitive string starting from 'distrcit' or 'district' to end
    res = re.sub(r'(?i)\bdistrcit\b.*', '', val)
    res = re.sub(r'(?i)\bdistrict\b.*', '', res)
    print(f"Orig: {val}  -->  New: {res.strip()}")
