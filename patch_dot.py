import os
fpath = r'engine\extractors\client6_format6.py'
with open(fpath, 'r', encoding='utf-8') as f:
    content = f.read()

# Replace the strip part to also strip dot (.)
old_str = 'result = re.sub(r\'\\s+\', \' \', result).strip(" :-/,")'
new_str = 'result = re.sub(r\'\\s+\', \' \', result).strip(" .:-/,")'

content_new = content.replace(old_str, new_str)

if content != content_new:
    with open(fpath, 'w', encoding='utf-8') as f:
        f.write(content_new)
    print('SUCCESS')
else:
    print('FAIL: Not found')
