from engine.extractors.client1_format1 import _normalize_eway_expiry_date

test_cases = [
    ("2026-02-16 23:59:00", "16-02-2026 23:59:00"),
    ("2026/02/16 23:59:00", "16-02-2026 23:59:00"),
    ("16-02-2026 23:59:00", "16-02-2026 23:59:00"),
    ("16.02.2026 23:59:00", "16.02.2026 23:59:00"),
    (None, None),
    ("", ""),
    ("Invalid Date", "Invalid Date")
]

print("Running E-Way Bill Date Normalization Tests...")
print("-" * 50)

passed = 0
for input_str, expected in test_cases:
    result = _normalize_eway_expiry_date(input_str)
    if result == expected:
        print(f"PASS: '{input_str}' -> '{result}'")
        passed += 1
    else:
        print(f"FAIL: '{input_str}' -> '{result}' (Expected: '{expected}')")

print("-" * 50)
print(f"Tests Passed: {passed}/{len(test_cases)}")
