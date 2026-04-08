
import os
import sys
import json
from google.api_core.client_options import ClientOptions
from google.cloud import documentai

PROJECT_ID = "silken-obelisk-468109-i6"
LOCATION = "us"
PROCESSOR_ID = "91a3ccbac8c501f8"
CREDENTIALS_PATH = r"c:\Users\kaviy\Downloads\wbai_doc_extractor_engine-maincopy\wbai_doc_extractor_engine-maincopy\engine\silken-obelisk-468109-i6-6cd0801ab952.json"

def process_document(file_path):
    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = CREDENTIALS_PATH
    opts = ClientOptions(api_endpoint=f"{LOCATION}-documentai.googleapis.com")
    client = documentai.DocumentProcessorServiceClient(client_options=opts)
    
    name = client.processor_path(PROJECT_ID, LOCATION, PROCESSOR_ID)
    with open(file_path, "rb") as f:
        content = f.read()
    
    raw_document = documentai.RawDocument(content=content, mime_type="application/pdf")
    request = documentai.ProcessRequest(name=name, raw_document=raw_document)
    result = client.process_document(request=request)
    return result.document

def main():
    pdf_path = "uploaded_invoice.pdf"
    if not os.path.exists(pdf_path):
        print(f"File {pdf_path} not found")
        return
    
    print(f"Processing {pdf_path}...")
    try:
        doc = process_document(pdf_path)
        # Save just the text and some structure for analysis
        analysis_data = {
            "text": doc.text,
            "pages": []
        }
        for page in doc.pages:
            page_info = {
                "page_number": page.page_number,
                "dimension": {"width": page.dimension.width, "height": page.dimension.height},
                "paragraphs": [doc.text[int(p.layout.text_anchor.text_segments[0].start_index):int(p.layout.text_anchor.text_segments[0].end_index)] for p in page.paragraphs if p.layout.text_anchor.text_segments]
            }
            analysis_data["pages"].append(page_info)
            
        with open("client6_analysis.json", "w", encoding="utf-8") as f:
            json.dump(analysis_data, f, indent=2)
        print("Analysis data saved to client6_analysis.json")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    main()
