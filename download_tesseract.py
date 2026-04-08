import urllib.request
import ssl

url = "https://github.com/UB-Mannheim/tesseract/releases/download/v5.4.0.20240606/tesseract-ocr-w64-setup-5.4.0.20240606.exe"
print(f"Downloading Tesseract from {url}...")

try:
    context = ssl._create_unverified_context()
    with urllib.request.urlopen(url, context=context) as response, open("tesseract_installer.exe", 'wb') as out_file:
        data = response.read()
        out_file.write(data)
    print("Download successful. Now you can run tesseract_installer.exe to install Tesseract.")
except Exception as e:
    print(f"Failed to download: {e}")
