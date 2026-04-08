
import os
import sys
import json
import logging

# Add project root to sys.path
project_root = r"c:\Users\kaviy\Downloads\wbai_doc_extractor_engine-maincopy\wbai_doc_extractor_engine-maincopy"
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from engine.extractors import client6_format6

logging.basicConfig(level=logging.INFO)

def main():
    pdf_path = os.path.join(project_root, "uploaded_invoice.pdf")
    if not os.path.exists(pdf_path):
        print(f"PDF not found at {pdf_path}")
        return

    print(f"Running extraction on {pdf_path}...")
    result = client6_format6.run(pdf_path)
    
    print("\n--- EXTRACTION RESULT ---")
    print(json.dumps(result, indent=2))
    print("--------------------------")

if __name__ == "__main__":
    main()
