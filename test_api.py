import requests
import os
import json

# Configuration
API_URL = "http://localhost:8000/extract"
# Use one of the existing PDFs found in the workspace
PDF_PATH = r"uploads\UltraTechCement_Invoice_20260109_135558_302792.pdf"
CLIENT_ID = 1
FORMAT_ID = 1

def test_extraction():
    if not os.path.exists(PDF_PATH):
        print(f"Error: PDF file not found at {PDF_PATH}")
        return

    print(f"Sending {PDF_PATH} to API...")
    
    with open(PDF_PATH, 'rb') as f:
        files = {'file': (os.path.basename(PDF_PATH), f, 'application/pdf')}
        params = {'client_id': CLIENT_ID, 'format_id': FORMAT_ID}
        
        try:
            response = requests.post(API_URL, files=files, params=params)
            
            if response.status_code == 200:
                print("\nSUCCESS! Extraction result:")
                print(json.dumps(response.json(), indent=2))
            else:
                print(f"\nFAILED! Status Code: {response.status_code}")
                print(f"Error: {response.text}")
                
        except Exception as e:
            print(f"\nAn error occurred: {e}")

if __name__ == "__main__":
    test_extraction()
