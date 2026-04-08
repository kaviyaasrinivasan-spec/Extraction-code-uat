import os
import re

# Current user's extractors directory
extractors_dir = os.path.join(os.getcwd(), "engine", "extractors")

print(f"Target directory: {extractors_dir}")

# Pattern for CROPS_FOLDER or DEFAULT_CROP_DIR
# Using (?:...) for non-capturing groups so \1 is always the variable name
crops_pattern = re.compile(r'(CROPS_FOLDER|DEFAULT_CROP_DIR)\s*=\s*(?:os\.path\.normpath\()?[r|"]*C:\\Users\\[^")]+[")]')

# Pattern for CREDENTIALS_PATH
creds_pattern = re.compile(r'(CREDENTIALS_PATH)\s*=\s*(?:os\.path\.normpath\()?[r|"]*(?:/root/|C:\\Users\\)[^")]+[")]')

# Pattern for debug_dir
debug_dir_pattern = re.compile(r'(debug_dir)\s*=\s*(?:os\.path\.normpath\()?[r|"]*(?:c:\\Users\\)[^")]+[")]')

def fix_file(filepath):
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    # Define dynamic replacements
    replacement_header = """
# Path Configuration (Dynamic)
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ENGINE_DIR = os.path.dirname(SCRIPT_DIR)
"""
    
    # Check if we need to add the header
    if 'ENGINE_DIR =' not in content and ('CROPS_FOLDER' in content or 'CREDENTIALS_PATH' in content or 'DEFAULT_CROP_DIR' in content or 'debug_dir' in content):
        # Insert after "import os"
        content = re.sub(r'^(import os)', r'\1\n' + replacement_header, content, flags=re.MULTILINE)

    # Replacements (using \1 for the variable name)
    new_content = crops_pattern.sub(r'\1 = os.path.join(ENGINE_DIR, "crop")', content)
    new_content = creds_pattern.sub(r'\1 = os.path.join(ENGINE_DIR, "silken-obelisk-468109-i6-6cd0801ab952.json")', new_content)
    new_content = debug_dir_pattern.sub(r'\1 = os.path.join(ENGINE_DIR, "gc_crops_verify", "delivery_debug_f1")', new_content)
    
    # Generic fix for any other C:\Users paths
    new_content = re.sub(r'r"c:\\Users\\avin4\\[^"]+"', r'os.getcwd()', new_content, flags=re.IGNORECASE)

    if new_content != content:
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(new_content)
        return True
    return False

for filename in os.listdir(extractors_dir):
    if filename.endswith(".py"):
        filepath = os.path.join(extractors_dir, filename)
        try:
            if fix_file(filepath):
                print(f"Fixed {filename}")
        except Exception as e:
            print(f"Error fixing {filename}: {e}")
