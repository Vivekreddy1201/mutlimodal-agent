import re
import io
from pypdf import PdfReader

def extract_youtube_id(url: str) -> str | None:
    """
    Extracts the YouTube 11-character video ID from various YouTube URL formats.
    """
    if not url:
        return None
    
    # Common YouTube URL patterns
    patterns = [
        r'(?:v=|\/embed\/|\/shorts\/|\/v\/|youtu\.be\/|\/watch\?v%3D|^youtube\.com\/watch\?v=)([a-zA-Z0-9_-]{11})',
        r'youtube\.com/watch\?v=([a-zA-Z0-9_-]{11})',
        r'youtu\.be/([a-zA-Z0-9_-]{11})',
        r'youtube\.com/embed/([a-zA-Z0-9_-]{11})',
        r'youtube\.com/shorts/([a-zA-Z0-9_-]{11})',
        r'youtube\.com/v/([a-zA-Z0-9_-]{11})'
    ]
    
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
            
    return None

def extract_text_from_pdf(pdf_bytes: bytes) -> str:
    """
    Extracts text content from PDF bytes using PyPDF.
    Returns empty string if no text could be extracted (e.g. scanned PDF).
    """
    if not pdf_bytes:
        return ""
        
    try:
        pdf_file = io.BytesIO(pdf_bytes)
        reader = PdfReader(pdf_file)
        text_content = []
        
        for page in reader.pages:
            page_text = page.extract_text()
            if page_text:
                text_content.append(page_text)
                
        return "\n".join(text_content).strip()
    except Exception as e:
        print(f"Error parsing PDF with PyPDF: {e}")
        return ""
