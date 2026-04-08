with open('engine/extractors/docai_page_text_debug.txt', 'r', encoding='utf-8') as f:
    text = f.read()

pages = text.split('=== PAGE 1 TEXT ===')
last_page = pages[-1]

with open('last_page.txt', 'w', encoding='utf-8') as f:
    f.write(last_page)
