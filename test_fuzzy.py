import difflib

def test_fuzzy(value, from_val):
    ratio = difflib.SequenceMatcher(None, value.lower(), from_val.lower()).ratio()
    print(f"Value: {value}, From: {from_val}, Ratio: {ratio}")

test_fuzzy("EWB", "EWB")
