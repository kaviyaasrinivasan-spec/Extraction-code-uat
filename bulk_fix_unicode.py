
import os

file_path = r'engine\extractors\client1_format1.py'
backup_path = r'engine\extractors\client1_format1.py.bak'

# Read as binary
with open(file_path, 'rb') as f:
    content = f.read()

# Create backup
with open(backup_path, 'wb') as f:
    f.write(content)

# Define replacements for common mojibake/unicode sequences found in results
replacements = [
    (b'\xc3\xa2\xe2\x80\xa0\xe2\x80\x99', b' -> '),
    (b'\xc3\xa2\xe2\x80\x9a\xc2\xb9', b'Rs.'),
    (b'\xc3\xa2\xc5\x93\xe2\x80\x9c', b'[v]'),
    (b'\xc3\x82\xc2\xb0', b' deg'),
    (b'\xc3\xa2\xe2\x82\xac\xe2\x80\x9d', b' -- '),
    (b'\xc3\xa2\xc5\xa1\xc2\xa0', b' [!] '),
    (b'\xc3\xa2\xe2\x82\xac\xc2\xa2', b' * '),
    (b'\xc3\xa2\xc5\x93\xe2\x80\x94', b' [X] '),
    (b'\xe2\x86\x94', b' <-> '),
    (b'\xe2\x86\x92', b' -> '),
    (b'\xe2\x9c\x93', b' [v] '),
    (b'\xe2\x9c\x97', b' [X] '),
    (b'\xc2\xb0', b' deg'),
    (b'\xe2\x80\x94', b'--'),
    (b'\xe2\x80\x93', b'-'),
    (b'\xe2\x80\x9a', b','),
    (b'\xe2\x86\x92', b'->'),
]

new_content = content
for old, new in replacements:
    new_content = new_content.replace(old, new)

# Final pass: replace any remaining non-ASCII bytes with '?'
final_bytes = bytearray()
for b in new_content:
    if b > 127:
        final_bytes.append(ord('?'))
    else:
        final_bytes.append(b)

with open(file_path, 'wb') as f:
    f.write(final_bytes)

print(f"Successfully processed {file_path}")
