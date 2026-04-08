
import os
import sys
from PyPDF2 import PdfReader

def analyze_pdf(path):
    if not os.path.exists(path):
        print(f"File not found: {path}")
        return
    
    try:
        reader = PdfReader(path)
        first_page = reader.pages[0]
        text = first_page.extract_text()
        print(f"--- TEXT FROM {os.path.basename(path)} ---")
        print(text[:2000])
        print("------------------------------------------")
    except Exception as e:
        print(f"Error reading PDF: {e}")

if __name__ == "__main__":
    analyze_pdf("uploaded_invoice.pdf")
    analyze_pdf("uploaded_captured.pdf")
