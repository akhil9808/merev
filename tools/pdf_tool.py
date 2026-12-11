
# Canonical capability required by this provider.
required_capability = "file_read"

from pypdf import PdfReader


MAX_OUTPUT_CHARS = 5000
MAX_PDF_PAGES = 20


def read_pdf(path: str, max_pages: int = MAX_PDF_PAGES) -> str:
    """
    Read text from a PDF file within bounded page and character limits.

    Returns:
        Extracted text or an error string.
    """

    try:
        reader = PdfReader(path)
        total_pages = len(reader.pages)
        page_limit = max(1, int(max_pages))

        pages = []
        total_chars = 0

        for idx, page in enumerate(reader.pages):
            if idx >= page_limit or total_chars >= MAX_OUTPUT_CHARS:
                break
            content = page.extract_text()
            if content:
                pages.append(content)
                total_chars += len(content)

        text = "\n".join(pages)[:MAX_OUTPUT_CHARS]
        if total_pages > page_limit:
            notice = f"\n[Truncated PDF: processed {min(total_pages, page_limit)} of {total_pages} pages]"
            return (text[: max(0, MAX_OUTPUT_CHARS - len(notice))] + notice)
        return text

    except Exception as e:
        return f"PDF error: {e}"


def run(input_data):
    """
    ToolRegistry entry point.

    Accepts:
        PDF file path

    Returns:
        Extracted text
    """

    if not input_data:
        return "PDF error: No file path supplied."

    return read_pdf(str(input_data).strip())
