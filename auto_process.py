import os
import time
import shutil
import logging

# CONFIGURATION - Linux Server Paths (UAT / nonprod)
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
WATCH_DIR    = os.path.join(_SCRIPT_DIR, "input_pdfs")        # Generic input directory
COMPLETED_DIR = os.path.join(_SCRIPT_DIR, "completed_pdfs")  # Completed PDFs directory
CHECK_INTERVAL = 10        # seconds between checks

# Ensure directories exist
os.makedirs(WATCH_DIR, exist_ok=True)
os.makedirs(COMPLETED_DIR, exist_ok=True)

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def process_folder():
    """Main function to scan and process PDFs in the watch folder."""
    files = [f for f in os.listdir(WATCH_DIR) if f.lower().endswith(".pdf")]
    
    if not files:
        logger.info("No new PDFs found. Waiting...")
        return

    logger.info(f"Found {len(files)} PDFs to process.")

    for filename in files:
        pdf_path = os.path.join(WATCH_DIR, filename)
        logger.info(f"🚀 Processing: {filename}")
        
        try:
            # Placeholder for document processing logic
            success = True
            
            if success:
                logger.info(f"✅ Successfully processed {filename}.")
                # MOVE TO COMPLETED
                shutil.move(pdf_path, os.path.join(COMPLETED_DIR, filename))
                logger.info(f"📁 Moved to {COMPLETED_DIR}")
            else:
                logger.error(f"❌ Failed to process {filename}. It will stay in the folder for retry.")
        
        except Exception as e:
            logger.error(f"❌ Error during automation for {filename}: {e}")

if __name__ == "__main__":
    logger.info("🤖 Automation Service Started. Checking every 10 minutes...")
    while True:
        process_folder()
        time.sleep(CHECK_INTERVAL)
