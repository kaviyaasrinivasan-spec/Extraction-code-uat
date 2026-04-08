import re

cases = [
    "KANDAMANADI District : 607 (VILUPPURAM)",
    "VELLORE DIST. (M. CORP)",
    "DISTRICT VELLORE",
    "CHENNAI district"
]

for val in cases:
    res = re.split(r'(?i)\bdist(?:\w+|\.)?', val)[0]
    print(f"Orig: {val}  -->  New: {res.strip()}")
