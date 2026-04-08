import os
import glob
import re

extractors_dir = r"c:\Users\kaviy\Downloads\wbai_doc_extractor_engine-maincopy\wbai_doc_extractor_engine-maincopy\engine\extractors"

pattern = re.compile(
    r'(raise \w+\(\s*"Tesseract not found\. Install it or set TESSERACT_CMD environment variable\."\s*\))', 
    re.MULTILINE
)

replacement = """logger.warning("Tesseract not found. Continuing without local OCR fallback.")\n    return None"""

for filepath in glob.glob(os.path.join(extractors_dir, "*.py")):
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    new_content, count = pattern.subn(replacement, content)
    original_utils_pattern = re.compile(r'raise\s+RuntimeError\(\s*"Tesseract\s+not\s+found\.\s+Please\s+install\s+it\s+and\s+set\s+PATH\s+or\s+TESSERACT_CMD\."\s*\)', re.MULTILINE)
    new_content, count2 = original_utils_pattern.subn(replacement, new_content)
    
    if count > 0 or count2 > 0:
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(new_content)
        print(f"Patched {os.path.basename(filepath)}")
        
# Also patch engine/utils.py
utils_path = os.path.join(os.path.dirname(extractors_dir), "utils.py")
if os.path.exists(utils_path):
    with open(utils_path, 'r', encoding='utf-8') as f:
        content = f.read()
    new_content, count = pattern.subn(replacement, content)
    new_content, count2 = original_utils_pattern.subn("pass # Suppressed Tesseract error\n    return None", new_content)
    if count > 0 or count2 > 0:
        with open(utils_path, 'w', encoding='utf-8') as f:
            f.write(new_content)
        print("Patched engine/utils.py")
