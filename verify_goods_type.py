import re

def test_goods_type(content_name, text):
    # Primary Extraction (Match existing code)
    goods_type = "BAG" if re.search(r'\b(?:BAGS?|LOOSE)\b', text, re.IGNORECASE) else (
        "BULK" if re.search(r'\bBULK\b', text, re.IGNORECASE) else None
    )
    
    # Secondary Override (The new change)
    if content_name and "OPC" in content_name.upper() and re.search(r'\bLOOSE\b', text, re.IGNORECASE):
        # We simulate the override
        goods_type = "BULK"
        
    return goods_type

# Test Cases
tests = [
    ("OPC53", "CEMENT LOOSE", "BULK"),
    ("OPC43", "LOOSE DELIVERY", "BULK"),
    ("PPC", "CEMENT LOOSE", "BAG"), # Should remain BAG for PPC
    ("OPC53", "50KG BAGS", "BAG"),  # Should remain BAG
    ("PPC", "BULK CEMENT", "BULK")  # Should remain BULK
]

print("Running Goods Type Logic Tests:")
print("-" * 30)
for content, txt, expected in tests:
    result = test_goods_type(content, txt)
    status = "PASS" if result == expected else "FAIL"
    print(f"[{status}] Content: {content:6} | Text: {txt:15} | Result: {result:4} | Expected: {expected}")
