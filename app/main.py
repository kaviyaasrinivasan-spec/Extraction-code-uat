from fastapi import FastAPI, UploadFile, File, Form
import os
import uuid
import shutil
from pathlib import Path
from engine.extractor import run_extraction
from engine.extractors import client5_format5
from dotenv import load_dotenv
import json
from typing import List, Dict, Any, Optional

# Optional DB helpers
try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
except Exception:
    psycopg2 = None
    RealDictCursor = None

# Load .env file from project root
env_path = Path(__file__).parent.parent / ".env"
load_dotenv(dotenv_path=env_path)

app = FastAPI()

# Directory to keep original uploaded PDFs after processing
_PROJECT_ROOT = Path(__file__).parent.parent
COMPLETED_UPLOADS_DIR = _PROJECT_ROOT / "completed_pdfs"
COMPLETED_UPLOADS_DIR.mkdir(exist_ok=True)

def _save_upload(file_bytes: bytes, original_filename: str) -> str:
    """Save uploaded file with a unique name to avoid stale-file collisions."""
    os.makedirs("uploads", exist_ok=True)
    ext = os.path.splitext(original_filename)[1] or ".pdf"
    unique_name = f"{uuid.uuid4().hex}{ext}"
    pdf_path = os.path.join("uploads", unique_name)
    with open(pdf_path, "wb") as f:
        f.write(file_bytes)
    return pdf_path


# /extract → returns raw_data + final_data
@app.post("/extract")
async def extract_invoice(
    client_id: int,
    format_id: int,
    branch: str = Form("SANKAGIRI"), # Added branch support
    file: UploadFile = File(...)
):
    original_filename = file.filename or "upload.pdf"
    file_bytes = await file.read()
    pdf_path = _save_upload(file_bytes, original_filename)

    try:
        result = run_extraction(pdf_path, client_id, format_id, branch_name=branch) # Pass branch
    finally:
        try:
            os.remove(pdf_path)
        except Exception:
            pass

    return result


# /debug-text → returns raw DocAI text for debugging null fields
@app.post("/debug-text")
async def debug_text(
    client_id: int = 4,
    format_id: int = 4,
    file: UploadFile = File(...)
):
    """Upload a PDF to see what raw text Google DocAI extracts — useful for debugging null fields."""
    import importlib
    file_bytes = await file.read()
    pdf_path = _save_upload(file_bytes, file.filename or "upload.pdf")
    try:
        module_name = f"engine.extractors.client{client_id}_format{format_id}"
        mod = importlib.import_module(module_name)
        text = mod.process_document_docai(pdf_path)
        lines = text.splitlines()
        return {
            "uploaded_file": file.filename,
            "total_chars": len(text),
            "total_lines": len(lines),
            "raw_text": text,
            "lines_preview": lines[:80]
        }
    except Exception as e:
        return {"error": str(e)}
    finally:
        try:
            os.remove(pdf_path)
        except Exception:
            pass


def _db_connect():
    """Connect to Postgres using environment variables. Returns a connection or None."""
    if not psycopg2:
        return None
    dbname = os.getenv("DB_NAME") or os.getenv("POSTGRES_DB") or os.getenv("PGDATABASE")
    user = os.getenv("DB_USER") or os.getenv("POSTGRES_USER") or os.getenv("PGUSER")
    password = os.getenv("DB_PASSWORD") or os.getenv("POSTGRES_PASSWORD") or os.getenv("PGPASSWORD")
    host = os.getenv("DB_HOST") or os.getenv("POSTGRES_HOST") or os.getenv("PGHOST") or "localhost"
    port = int(os.getenv("DB_PORT") or os.getenv("POSTGRES_PORT") or 5432)
    try:
        conn = psycopg2.connect(dbname=dbname, user=user, password=password, host=host, port=port)
        return conn
    except Exception:
        return None


@app.get("/api/duplicates/count")
def get_duplicate_count():
    """Return count of rows in `doc_processing_log` with erp_entry_status = 'Duplicate' (case-insensitive)."""
    conn = _db_connect()
    if not conn:
        return {"ok": False, "error": "DB client not available or connection failed"}
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT COUNT(*) AS cnt FROM doc_processing_log WHERE UPPER(erp_entry_status) = 'DUPLICATE';")
            row = cur.fetchone()
            return {"ok": True, "duplicate_count": int(row['cnt'] or 0)}
    except Exception as e:
        return {"ok": False, "error": str(e)}
    finally:
        try:
            conn.close()
        except Exception:
            pass


@app.get("/api/duplicates/recent")
def get_recent_duplicates(limit: int = 20):
    """Return recent uploads from `doc_processing_log` with ERP status and duplicate flag."""
    conn = _db_connect()
    if not conn:
        return {"ok": False, "error": "DB client not available or connection failed"}
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT doc_id, doc_file_name, uploaded_on, erp_entry_status, overall_status
                FROM doc_processing_log
                ORDER BY uploaded_on DESC
                LIMIT %s
                """,
                (limit,)
            )
            rows = cur.fetchall() or []
            out: List[Dict[str, Any]] = []
            for r in rows:
                status = (r.get('erp_entry_status') or '').strip()
                is_dup = status.upper() == 'DUPLICATE'
                out.append({
                    'doc_id': r.get('doc_id'),
                    'filename': r.get('doc_file_name'),
                    'uploaded_on': r.get('uploaded_on').isoformat() if r.get('uploaded_on') else None,
                    'erp_entry_status': status,
                    'overall_status': r.get('overall_status'),
                    'is_duplicate': is_dup
                })
            return {"ok": True, "items": out}
    except Exception as e:
        return {"ok": False, "error": str(e)}
    finally:
        try:
            conn.close()
        except Exception:
            pass


@app.post("/extract-pod")
async def extract_pod(
    upload_id: int = Form(...),
    file: UploadFile = File(...),
):
    """Splits POD PDF, classifies pages, and updates DB."""
    original_filename = file.filename or "pod_upload.pdf"
    file_bytes = await file.read()
    pdf_path = _save_upload(file_bytes, original_filename)
    
    try:
        # Pass client_id/branch_name to splitting logic (TBD: if client_id is the string name)
        # Using a generic name if client_id is not passed, but in pod-upload it's usually there
        branch = str(upload_id) # Using upload_id as fallback if needed, but client_id is preferred
        success, result = client5_format5.split_and_process_pod(pdf_path, original_filename, branch_name="Arakkonam") # Default
        return {"ok": success, "upload_id": upload_id, "result": result}
    except Exception as e:
        import traceback
        err = traceback.format_exc()
        return {"ok": False, "upload_id": upload_id, "error": str(e), "traceback": err}
    finally:
        # Move original to completed_pdfs/ instead of deleting
        if os.path.exists(pdf_path):
            dest = COMPLETED_UPLOADS_DIR / original_filename
            shutil.move(pdf_path, str(dest))


@app.post("/api/pod-upload")
async def api_pod_upload(
    files: List[UploadFile] = File(...),
    client_id: Optional[str] = Form(None),
    doc_format_id: Optional[str] = Form(None),
):
    """Frontend-compatible POD upload endpoint.
    Accepts multiple files, saves binary to DB.
    """
    results = []
    conn = _db_connect()
    if not conn:
        return {"status": "error", "message": "DB connection failed"}
        
    try:
        with conn.cursor() as cur:
            for upload_file in files:
                original_filename = upload_file.filename or "pod_upload.pdf"
                file_bytes = await upload_file.read()
                
                # Determine mapping based on client_id field which acts as 'branch'
                branch = client_id if client_id else "Arakkonam"
                c_id = 1 if branch == "Arakkonam" else 3 if branch == "Tadapatri" else 5
                f_id = 1 if branch == "Arakkonam" else 3 if branch == "Tadapatri" else 5
                
                # Insert directly into DB with file_data
                cur.execute(
                    "INSERT INTO doc_processing_log (doc_file_name, client_id, doc_format_id, data_extraction_status, file_data) VALUES (%s, %s, %s, %s, %s) RETURNING doc_id",
                    (original_filename, c_id, f_id, 'Not Started', psycopg2.Binary(file_bytes))
                )
                doc_id = cur.fetchone()[0]
                results.append({
                    "filename": original_filename,
                    "doc_id": doc_id,
                    "ok": True
                })
                
                # Backup folder
                os.makedirs("/root/boostentry_pdf", exist_ok=True)
                with open(f"/root/boostentry_pdf/{original_filename}", "wb") as bf:
                    bf.write(file_bytes)
                    
        conn.commit()
        return {"status": "success", "results": results}
    except Exception as e:
        import traceback
        return {"status": "error", "message": str(e), "traceback": traceback.format_exc()}
    finally:
        conn.close()
