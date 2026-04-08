def simulate_utcl_override(consignee, destination):
    # This simulates the logic added to client1_format1.py
    if consignee and consignee.upper().startswith("UTCL"):
        parts = consignee.split()
        if len(parts) >= 2:
            new_dest = parts[1].strip(",. ")
            if new_dest:
                print(f"  [UTCL Override] Overriding destination '{destination}' with '{new_dest}' (from consignee)")
                destination = new_dest
    return destination

test_cases = [
    ("UTCL POONAMALLE", "CHENNAI", "POONAMALLE"),
    ("utcl poonamalle", "CHENNAI", "poonamalle"),
    ("UTCL, POONAMALLE", "CHENNAI", "POONAMALLE"),
    ("UltraTech Cement Limited", "CHENNAI", "CHENNAI"), # Should NOT override
    ("UTCL", "CHENNAI", "CHENNAI"), # No second word, should NOT override
    ("UTCL POONAMALLE HIGH ROAD", "CHENNAI", "POONAMALLE"), # Takes second word
]

print("Running UTCL Destination Override Tests...")
print("-" * 50)

passed = 0
for cons, dest, expected in test_cases:
    result = simulate_utcl_override(cons, dest)
    if result.upper() == expected.upper():
        print(f"PASS: Consignee='{cons}', OrigDest='{dest}' -> FinalDest='{result}'")
        passed += 1
    else:
        print(f"FAIL: Consignee='{cons}', OrigDest='{dest}' -> FinalDest='{result}' (Expected: '{expected}')")

print("-" * 50)
print(f"Tests Passed: {passed}/{len(test_cases)}")
