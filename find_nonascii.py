
import os
import sys

file_path = r'engine\extractors\client1_format1.py'
output_path = 'non_ascii_results.txt'

with open(file_path, 'rb') as f:
    content = f.read()

lines = content.splitlines()
with open(output_path, 'w', encoding='utf-8') as f_out:
    found = False
    for i, line in enumerate(lines):
        if any(b > 127 for b in line):
            found = True
            byte_values = " ".join([hex(b) for b in line if b > 127])
            try:
                decoded = line.decode('latin-1')
                f_out.write(f"Line {i+1} (Bytes: {byte_values}): {decoded.strip()}\n")
            except Exception as e:
                f_out.write(f"Line {i+1} (Bytes: {byte_values}): <binary data error: {e}>\n")

    if not found:
        f_out.write("No non-ASCII characters found.\n")

print(f"Done. Results in {output_path}")
