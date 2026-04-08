import os
import logging
from typing import Optional, Dict, Any

# ============================================
# 📍 PATH CONFIGURATION
# ============================================
PROJECT_ROOT = "/root/wbai_doc_extractor_engine-maincopy"
_ENGINE = os.path.join(PROJECT_ROOT, "engine")
SPLIT_DIR = os.path.join(PROJECT_ROOT, "split_pdfs")
os.makedirs(SPLIT_DIR, exist_ok=True)

logger = logging.getLogger(__name__)

def run(pdf_path: str, client_id: int = 5, format_id: int = 5,
        upload_id: Optional[int] = None, branch_name: str = "Arakkonam", **kwargs) -> Dict[str, Any]:
    """Standard entry point called by the extractor engine. POD logic disabled."""
    filename = os.path.basename(pdf_path)
    logger.info(f"Received {filename} for processing, but POD extraction is disabled.")
    
    return {
        "ok": False,
        "client_id": client_id,
        "format_id": format_id,
        "message": "POD processing logic has been entirely removed.",
        "result": {}
    }

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("🚀 Module Initialized. Extractor Disabled.")
