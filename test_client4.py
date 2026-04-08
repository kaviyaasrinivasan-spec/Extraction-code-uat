"""
======================================================
  WBAI — Client 4 / Format 4  →  LOCAL TEST SCRIPT
  (Server thaeva illai! Direct extract pannum)
======================================================

HOW TO RUN:
  python test_client4.py "C:\\path\\to\\your\\invoice.pdf"

OR change PDF_PATH below and just run:
  python test_client4.py
"""

import sys
import os
import json

# ─────────────────────────────────────────────────────────────
# 👇 PDF PATH — idhai change pannum (or command line la kudukurom)
# ─────────────────────────────────────────────────────────────
PDF_PATH = r""   # Example: r"C:\Users\kaviy\Desktop\karur_invoice.pdf"
# ─────────────────────────────────────────────────────────────


def main():
    # Command line argument check
    if len(sys.argv) > 1:
        pdf = sys.argv[1]
    else:
        pdf = PDF_PATH

    # PDF path validation
    if not pdf:
        print("=" * 60)
        print("❌  ERROR: PDF path kudukkalai!")
        print("=" * 60)
        print()
        print("  Option 1 — Script la PDF path set pannum:")
        print("    PDF_PATH = r\"C:\\path\\to\\invoice.pdf\"")
        print()
        print("  Option 2 — Command line la run pannum:")
        print("    python test_client4.py \"C:\\path\\to\\invoice.pdf\"")
        print()
        sys.exit(1)

    if not os.path.exists(pdf):
        print(f"❌  File not found: {pdf}")
        print("   PDF file correct-ah irukka check pannum!")
        sys.exit(1)

    print()
    print("=" * 60)
    print("  🔍 WBAI — CLIENT 4 / FORMAT 4 EXTRACTOR TEST")
    print("=" * 60)
    print(f"  📄 File   : {os.path.basename(pdf)}")
    print(f"  📁 Path   : {pdf}")
    print(f"  📦 Size   : {os.path.getsize(pdf) / 1024:.1f} KB")
    print("=" * 60)
    print()
    print("  ⏳ Extracting... please wait (20-40 seconds)...")
    print()

    # ── Project root la irundhu import pannum ──
    project_root = os.path.dirname(os.path.abspath(__file__))
    if project_root not in sys.path:
        sys.path.insert(0, project_root)

    try:
        from engine.extractors import client4_format4
    except ImportError as e:
        print(f"❌  Import Error: {e}")
        print()
        print("   Fix: Project root folder la irundhu run pannunga:")
        print(f"   cd \"{project_root}\"")
        print("   python test_client4.py")
        sys.exit(1)

    # ── Run extraction ──
    try:
        result = client4_format4.run(pdf)
    except Exception as e:
        print(f"❌  Extraction Failed: {e}")
        import traceback
        print()
        print("--- Full Error ---")
        traceback.print_exc()
        sys.exit(1)

    if not result:
        print("⚠️  No data extracted! PDF correct-ah irukka check pannum.")
        sys.exit(1)

    # ── Pretty print results ──
    print("=" * 60)
    print("  ✅  EXTRACTION COMPLETE!")
    print("=" * 60)

    # Count filled vs empty fields
    filled = sum(1 for v in result.values() if v not in (None, "", [], {}))
    total  = len(result)
    empty  = total - filled

    print(f"  📊 Total Fields : {total}")
    print(f"  ✅ Filled       : {filled}")
    print(f"  ⚠️  Empty        : {empty}")
    print()

    # ── Field-by-field display ──
    print("─" * 60)
    print(f"  {'FIELD':<30}  {'VALUE'}")
    print("─" * 60)

    # Important fields first
    priority_fields = [
        "Invoice No", "Invoice Date", "Date",
        "Consignment No", "GC No", "LR No",
        "Vehicle", "Vehicle No",
        "E-Way Bill No", "EWayBillNo",
        "Consignee", "Consignor",
        "Source", "Destination",
        "Delivery Address",
        "Actual Weight", "ActualWeight",
        "Rate",
    ]

    printed = set()

    # Priority fields first
    for field in priority_fields:
        if field in result:
            val = result[field]
            display = str(val) if val not in (None, "", [], {}) else "— (empty)"
            status  = "✅" if val not in (None, "", [], {}) else "⚠️ "
            print(f"  {status} {field:<28}  {display}")
            printed.add(field)

    # Remaining fields
    has_others = False
    for field, val in result.items():
        if field in printed:
            continue
        if not has_others:
            print("─" * 60)
            print(f"  (other fields)")
            has_others = True
        display = str(val) if val not in (None, "", [], {}) else "— (empty)"
        status  = "✅" if val not in (None, "", [], {}) else "⚠️ "
        print(f"  {status} {field:<28}  {display}")

    print("─" * 60)
    print()

    # ── Save to JSON ──
    out_path = pdf.replace(".pdf", "_extracted.json").replace(".PDF", "_extracted.json")
    try:
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2, ensure_ascii=False)
        print(f"  💾 JSON saved : {out_path}")
    except Exception as e:
        print(f"  ⚠️  JSON save failed: {e}")

    print()
    print("  🎉 Test complete!")
    print("=" * 60)
    print()

    return result


if __name__ == "__main__":
    main()
