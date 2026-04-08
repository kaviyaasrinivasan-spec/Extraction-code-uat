import os
import re

extractors_dir = r"c:\Users\kaviy\Downloads\wbai_doc_extractor_engine-maincopy\wbai_doc_extractor_engine-maincopy\engine\extractors"

# Pattern for CROPS_FOLDER
crops_pattern = re.compile(r'CROPS_FOLDER\s*=\s*os\.path\.normpath\(r"C:\\Users\\[^"]+\\crop"\)')
crops_replacement = 'CROPS_FOLDER = os.path.join(os.getcwd(), "crop")'

# Pattern for CREDENTIALS_PATH
# This handles the root path and the mangled \r\n comments
creds_pattern = re.compile(r'CREDENTIALS_PATH\s*=\s*"/root/wbai_doc_extractor_engine-maincopy/engine/silken-obelisk-468109-i6-6cd0801ab952\.json"')
creds_replacement = 'CREDENTIALS_PATH = os.path.join(os.path.dirname(__file__), "..", "silken-obelisk-468109-i6-6cd0801ab952.json")'

# Pattern for mangled comment creds
mangled_pattern = re.compile(r'# Dynamic path — works on any machine.*CREDENTIALS_PATH = os\.path\.normpath\(.*os\.path\.join\(os\.path\.dirname\(__file__\), "..", "silken-obelisk-468109-i6-6cd0801ab952\.json"\).*\)', re.DOTALL)
mangled_replacement = 'CREDENTIALS_PATH = os.path.join(os.path.dirname(__file__), "..", "silken-obelisk-468109-i6-6cd0801ab952.json")'

for filename in os.listdir(extractors_dir):
    if filename.endswith(".py") and "client" in filename:
        filepath = os.path.join(extractors_dir, filename)
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
        
        new_content = crops_pattern.sub(crops_replacement, content)
        new_content = creds_pattern.sub(creds_replacement, new_content)
        new_content = mangled_pattern.sub(mangled_replacement, new_content)
        
        if new_content != content:
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(new_content)
            print(f"Fixed {filename}")
