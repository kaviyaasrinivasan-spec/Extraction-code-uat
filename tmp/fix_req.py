import os

req_path = r"c:\Users\kaviy\Downloads\wbai_doc_extractor_engine-maincopy\wbai_doc_extractor_engine-maincopy\requirements.txt"
content = """# ---------------------------------------------------------
# WBAI Document Extractor Engine — Full Requirements
# Scanned from entire codebase (all .py imports)
# ---------------------------------------------------------

# Core API Framework
fastapi>=0.100.0
uvicorn[standard]>=0.23.0
python-multipart>=0.0.6

# Image & PDF Processing
Pillow>=10.0.0
pdf2image>=1.16.3
opencv-python-headless>=4.8.0.0
pillow-heif>=0.13.0
numpy>=1.24.0
PyMuPDF>=1.23.0
PyPDF2>=3.0.0

# OCR
pytesseract>=0.3.10

# AI / LLM APIs
openai>=1.0.0
google-cloud-documentai>=2.20.0
google-generativeai>=0.4.0

# Web / HTTP
requests>=2.31.0
aiofiles>=23.2.0
flask>=2.3.0

# Database
psycopg2-binary>=2.9.0

# Utilities
python-dotenv>=1.0.0
"""

with open(req_path, "w", encoding="utf-8") as f:
    f.write(content)

print(f"Successfully updated {req_path} with PyPDF2 and UTF-8 encoding.")
