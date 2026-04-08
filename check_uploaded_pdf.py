
import os
import sys
import logging

# Add project root to sys.path
project_root = r"c:\Users\kaviy\Downloads\wbai_doc_extractor_engine-maincopy\wbai_doc_extractor_engine-maincopy"
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from engine.extractors.client2_format2 import process_document_docai

logging.basicConfig(level=logging.INFO)

def main():
    pdf_path = os.path.join(project_root, "uploaded_invoice.pdf")
    if not os.path.exists(pdf_path):
        print(f"PDF not found at {pdf_path}")
        return

    print(f"Processing {pdf_path}...")
    try:
        doc = process_document_docai(pdf_path)
        with open("uploaded_invoice_text.txt", "w", encoding="utf-8") as f:
            f.write(doc.text)
        print("Text saved to uploaded_invoice_text.txt")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    main()
