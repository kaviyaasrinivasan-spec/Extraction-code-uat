import importlib
import time
import logging

from engine.transformers import transform

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Transient error keywords — these trigger an automatic retry.
# Permanent errors (wrong module, bad file, etc.) skip retrying immediately.
# ---------------------------------------------------------------------------
_TRANSIENT_KEYWORDS = (
    "timeout", "timed out",
    "503", "502", "500",
    "connection", "reset", "eof",
    "quota", "rate limit", "resource exhausted",
    "unavailable", "internal server error",
    "docai error",                   # our own RuntimeError wrapper
    "google docai",
)

def _is_transient(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(kw in msg for kw in _TRANSIENT_KEYWORDS)


def run_extraction(pdf_path: str, client_id: str, format_id: str, branch_name: str = "Arakkonam",
                   max_retries: int = 2, base_delay: float = 3.0):
    """
    Run extraction with automatic retry on transient errors.

    Strategy:
      - Attempt 1  → immediately
      - Attempt 2  → wait base_delay  seconds  (3 s)
      - Attempt 3  → wait base_delay*2 seconds  (6 s)
    Only errors whose message contains a known transient keyword are retried.
    Permanent errors (ImportError, FileNotFoundError, etc.) are NOT retried.
    """
    # Load the extractor module once (this never needs to be retried)
    module_name = f"engine.extractors.client{client_id}_format{format_id}"
    try:
        extractor_module = importlib.import_module(module_name)
        if not hasattr(extractor_module, "run"):
            raise ImportError(f"Extractor {module_name} has no [run](cci:1://file:///c:/Users/kaviy/Downloads/wbai_doc_extractor_engine-maincopy/wbai_doc_extractor_engine-maincopy/engine/extractors/client5_format5.py:14:0-26:5) function")
    except (ImportError, ModuleNotFoundError) as e:
        logger.error(f"[extractor] Module load failed (permanent): {e}")
        return {"error": str(e)}

    last_error = None
    for attempt in range(1, max_retries + 2):          # attempts: 1, 2, 3
        try:
            import inspect
            sig = inspect.signature(extractor_module.run)
            params = sig.parameters
            
            kwargs = {}
            if "branch_name" in params or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
                kwargs["branch_name"] = branch_name
                
            raw_data   = extractor_module.run(pdf_path, **kwargs)
            final_data = transform(raw_data, client_id, format_id)

            if attempt > 1:
                logger.info(f"[extractor] Succeeded on attempt {attempt} for {module_name}")

            return {
                "client_id":  client_id,
                "format_id":  format_id,
                "raw_data":   raw_data,
                "final_data": final_data,
            }

        except Exception as exc:
            last_error = exc
            is_last    = (attempt == max_retries + 1)

            if is_last or not _is_transient(exc):
                # Either we've exhausted retries OR it's a permanent error → give up
                error_msg = str(exc)
                if not _is_transient(exc):
                    logger.error(f"[extractor] Permanent error (no retry): {error_msg}")
                else:
                    logger.error(f"[extractor] Failed after {attempt} attempt(s): {error_msg}")
                
                # --- NEW: Write error to a persistent log file for user to check ---
                try:
                    with open("extraction_errors.log", "a") as f:
                        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
                        f.write(f"[{timestamp}] File: {pdf_path} | Client: {client_id} | Format: {format_id} | Error: {error_msg}\n")
                except Exception:
                    pass
                # ------------------------------------------------------------------
                break


            # Transient error → wait and retry
            delay = base_delay * attempt          # 3 s, then 6 s
            logger.warning(
                f"[extractor] Attempt {attempt}/{max_retries + 1} failed "
                f"(transient). Retrying in {delay:.0f}s ... Error: {exc}"
            )
            time.sleep(delay)

    return {"error": str(last_error)}


