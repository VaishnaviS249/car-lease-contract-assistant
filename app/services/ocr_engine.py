import os
import io
import shutil
import logging
from pathlib import Path
from PIL import Image

logger = logging.getLogger(__name__)

# Configure Tesseract OCR binary path for Windows if available
TESSERACT_CANDIDATES = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    shutil.which("tesseract"),
]

try:
    import pytesseract
    for candidate in TESSERACT_CANDIDATES:
        if candidate and os.path.exists(candidate):
            pytesseract.pytesseract.tesseract_cmd = candidate
            logger.info(f"Tesseract OCR path set to: {candidate}")
            break
except Exception as e:
    logger.warning(f"Failed to configure pytesseract path: {e}")

def extract_text_from_pdf(pdf_path: str) -> str:
    """
    Extracts text from a PDF file using a robust hybrid approach:
    1. Direct digital text extraction via PyMuPDF (fast & 100% accurate for digital PDFs).
    2. Fallback to pypdf if PyMuPDF fails.
    3. If extracted text is sparse (<50 chars, e.g. scanned document), performs OCR using
       PyMuPDF page rendering + pytesseract (or pdf2image + pytesseract).
    """
    pdf_path_str = str(pdf_path)
    full_text = ""

    # Strategy 1: Direct digital extraction with PyMuPDF (fitz)
    try:
        import fitz
        doc = fitz.open(pdf_path_str)
        pages_text = []
        for page in doc:
            txt = page.get_text()
            if txt:
                pages_text.append(txt)
        doc.close()
        full_text = "\n".join(pages_text).strip()
        if len(full_text) >= 50:
            logger.info(f"Extracted {len(full_text)} characters using direct PyMuPDF parser.")
            return full_text
    except Exception as e:
        logger.warning(f"PyMuPDF direct extraction failed: {e}")

    # Strategy 2: Direct digital extraction with pypdf
    if len(full_text) < 50:
        try:
            import pypdf
            reader = pypdf.PdfReader(pdf_path_str)
            pages_text = []
            for page in reader.pages:
                txt = page.extract_text()
                if txt:
                    pages_text.append(txt)
            combined = "\n".join(pages_text).strip()
            if len(combined) >= 50:
                logger.info(f"Extracted {len(combined)} characters using pypdf.")
                return combined
        except Exception as e:
            logger.warning(f"pypdf extraction failed: {e}")

    # Strategy 3: OCR via PyMuPDF page pixmap rendering + Tesseract
    logger.info("Direct text extraction found insufficient text. Falling back to OCR...")
    ocr_text = ""
    try:
        import fitz
        import pytesseract
        doc = fitz.open(pdf_path_str)
        for page_idx, page in enumerate(doc):
            pix = page.get_pixmap(dpi=200)
            img = Image.open(io.BytesIO(pix.tobytes("png")))
            text = pytesseract.image_to_string(img)
            ocr_text += text + "\n"
        doc.close()
        if len(ocr_text.strip()) > 0:
            logger.info(f"OCR successfully extracted {len(ocr_text)} characters.")
            return ocr_text
    except Exception as e:
        logger.warning(f"PyMuPDF + Tesseract OCR failed: {e}")

    # Strategy 4: OCR via pdf2image + Tesseract
    try:
        from pdf2image import convert_from_path
        import pytesseract
        pages = convert_from_path(pdf_path_str)
        for page in pages:
            text = pytesseract.image_to_string(page)
            ocr_text += text + "\n"
        if len(ocr_text.strip()) > 0:
            return ocr_text
    except Exception as e:
        logger.warning(f"pdf2image + Tesseract OCR failed: {e}")

    return full_text if full_text else ocr_text
