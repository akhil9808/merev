import os
import tempfile
import threading
import time
import traceback
from contextlib import contextmanager
from typing import Any, Dict, Optional


def _import_cv2():
    import cv2
    return cv2


def _import_numpy():
    import numpy as np
    return np


def _import_paddleocr():
    from paddleocr import PaddleOCR
    return PaddleOCR


def _import_pdf2image_convert():
    from pdf2image import convert_from_path
    return convert_from_path


IMAGE_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".bmp",
    ".webp",
    ".tiff",
}

PDF_EXTENSIONS = {
    ".pdf",
}


MAX_IMAGE_SIZE_MB = 25
MIN_IMAGE_BYTES = 100
MAX_IMAGE_DIMENSION = int(os.environ.get("MEREV_OCR_MAX_IMAGE_DIM", "4096"))
MAX_PDF_PAGES = int(os.environ.get("MEREV_OCR_MAX_PDF_PAGES", "20"))
PDF_PAGE_BATCH_SIZE = int(os.environ.get("MEREV_OCR_PDF_BATCH_SIZE", "5"))
OCR_PDF_DPI = int(os.environ.get("MEREV_OCR_PDF_DPI", "150"))
OCR_ESTIMATED_RAM_MB = 450.0


class OCRResult:

    def __init__(
        self,
        text: str = "",
        confidence: float = 0.0,
        pages: int = 1,
        success: bool = False,
        error: str = "",
        truncated: bool = False,
        total_pages: Optional[int] = None,
    ):
        self.text = text
        self.confidence = confidence
        self.pages = pages
        self.success = success
        self.error = error
        self.truncated = truncated
        self.total_pages = total_pages if total_pages is not None else pages

    def to_dict(self):

        return {
            "text": self.text,
            "confidence": self.confidence,
            "pages": self.pages,
            "success": self.success,
            "error": self.error,
            "truncated": self.truncated,
            "total_pages": self.total_pages,
        }


class OCREngine:

    def __init__(
        self,
        max_image_dimension: int = MAX_IMAGE_DIMENSION,
        max_pdf_pages: int = MAX_PDF_PAGES,
        pdf_batch_size: int = PDF_PAGE_BATCH_SIZE,
        pdf_dpi: int = OCR_PDF_DPI,
        eager: bool = False,
    ):
        self._lock = threading.RLock()
        self._ocr: Any = None
        self._active_ops: int = 0
        self._last_used_at: Optional[float] = None
        self._last_unloaded_at: float = 0.0
        self._max_image_dimension = max(256, int(max_image_dimension))
        self._max_pdf_pages = max(1, int(max_pdf_pages))
        self._pdf_batch_size = max(1, int(pdf_batch_size))
        self._pdf_dpi = max(72, int(pdf_dpi))

        self._register_lifecycle_hook()
        if eager:
            self._ensure_ocr()

    def _register_lifecycle_hook(self) -> None:
        try:
            from core.runtime.resource_lifecycle import (
                ComponentLifecycleHook,
                get_lifecycle_registry,
            )

            get_lifecycle_registry().register(
                ComponentLifecycleHook(
                    name="ocr_engine",
                    estimated_ram_mb=OCR_ESTIMATED_RAM_MB,
                    is_loaded_fn=self.is_loaded,
                    active_ops_fn=lambda: self._active_ops,
                    unload_fn=self.unload,
                    shutdown_fn=self.shutdown,
                    status_fn=self.get_lifecycle_status,
                )
            )
        except Exception:
            pass

    def _ensure_ocr(self):
        with self._lock:
            if self._ocr is None:
                PaddleOCR = _import_paddleocr()
                print("[OCREngine] Initializing PaddleOCR (lazy)...")
                self._ocr = PaddleOCR(
                    use_angle_cls=True,
                    lang="en",
                    enable_mkldnn=False,
                )
                print("[OCREngine] Ready")
            self._last_used_at = time.monotonic()
            return self._ocr

    @contextmanager
    def _active_guard(self):
        with self._lock:
            self._active_ops += 1
            self._last_used_at = time.monotonic()
        try:
            yield
        finally:
            with self._lock:
                self._active_ops = max(0, self._active_ops - 1)
                self._last_used_at = time.monotonic()

    def is_loaded(self) -> bool:
        with self._lock:
            return self._ocr is not None

    def get_lifecycle_status(self) -> Dict[str, Any]:
        with self._lock:
            idle_sec = (
                round(time.monotonic() - self._last_used_at, 2)
                if self._last_used_at is not None
                else None
            )
            return {
                "loaded": self._ocr is not None,
                "active_ops": self._active_ops,
                "idle_seconds": idle_sec,
                "max_image_dimension": self._max_image_dimension,
                "max_pdf_pages": self._max_pdf_pages,
                "pdf_batch_size": self._pdf_batch_size,
            }

    def unload(self, force: bool = False) -> bool:
        with self._lock:
            if self._ocr is None:
                return False
            if not force and self._active_ops > 0:
                return False
            self._ocr = None
            self._last_unloaded_at = time.monotonic()
            return True

    def unload_if_idle(self, idle_seconds: float = 180.0) -> bool:
        with self._lock:
            if self._ocr is None or self._active_ops > 0 or self._last_used_at is None:
                return False
            if (time.monotonic() - self._last_used_at) < max(0.0, float(idle_seconds)):
                return False
            return self.unload(force=False)

    def shutdown(self) -> None:
        self.unload(force=True)

    # ------------------------------------------------------------------
    # PUBLIC
    # ------------------------------------------------------------------

    def supports_file(self, file_path: str) -> bool:

        ext = os.path.splitext(file_path)[1].lower()

        return (
            ext in IMAGE_EXTENSIONS
            or ext in PDF_EXTENSIONS
        )

    def extract_text(self, file_path: str) -> OCRResult:

        try:

            if not os.path.exists(file_path):

                return OCRResult(
                    success=False,
                    error="File does not exist"
                )

            from core.runtime.resource_lifecycle import get_lifecycle_registry

            est_mb = OCR_ESTIMATED_RAM_MB if not self.is_loaded() else 64.0
            with get_lifecycle_registry().admitted_operation(
                operation="ocr_extract_text",
                estimated_ram_mb=est_mb,
            ) as lease:
                if not lease.admitted:
                    return OCRResult(
                        success=False,
                        error=f"OCR deferred due to memory budget: {lease.reason}",
                    )

                ext = os.path.splitext(file_path)[1].lower()

                if ext in IMAGE_EXTENSIONS:
                    return self._extract_from_image(file_path)

                if ext in PDF_EXTENSIONS:
                    return self._extract_from_pdf(file_path)

                return OCRResult(
                    success=False,
                    error=f"Unsupported file type: {ext}"
                )

        except Exception as e:

            return OCRResult(
                success=False,
                error=str(e)
            )

    # ------------------------------------------------------------------
    # IMAGE VALIDATION
    # ------------------------------------------------------------------

    def _is_valid_image(self, path: str) -> tuple[bool, str]:

        try:

            if not os.path.exists(path):

                return False, "Image does not exist"

            size = os.path.getsize(path)

            if size < MIN_IMAGE_BYTES:

                return False, "Image file too small"

            size_mb = size / (1024 * 1024)

            if size_mb > MAX_IMAGE_SIZE_MB:

                return False, f"Image exceeds {MAX_IMAGE_SIZE_MB}MB"

            cv2 = _import_cv2()
            image = cv2.imread(path)

            if image is None:

                return False, "OpenCV could not decode image"

            h, w = image.shape[:2]

            if h < 20 or w < 20:

                return False, "Image dimensions too small"

            return True, ""

        except Exception as e:

            return False, str(e)

    # ------------------------------------------------------------------
    # IMAGE PREPROCESSING
    # ------------------------------------------------------------------

    def _preprocess_image(self, image_path: str):

        cv2 = _import_cv2()
        np = _import_numpy()

        image = cv2.imread(image_path)

        if image is None:
            return None

        h, w = image.shape[:2]
        max_dim = max(h, w)
        if max_dim > self._max_image_dimension:
            scale = self._max_image_dimension / float(max_dim)
            new_w = max(1, int(w * scale))
            new_h = max(1, int(h * scale))
            image = cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_AREA)

        gray = cv2.cvtColor(
            image,
            cv2.COLOR_BGR2GRAY
        )

        # Denoise
        gray = cv2.fastNlMeansDenoising(gray)

        # Sharpen
        kernel = np.array([
            [0, -1, 0],
            [-1, 5, -1],
            [0, -1, 0]
        ])

        sharpened = cv2.filter2D(
            gray,
            -1,
            kernel
        )

        # Threshold
        processed = cv2.adaptiveThreshold(
            sharpened,
            255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY,
            11,
            2
        )

        return processed

    # ------------------------------------------------------------------
    # IMAGE OCR
    # ------------------------------------------------------------------

    def _extract_from_image(self, image_path: str) -> OCRResult:

        valid, reason = self._is_valid_image(image_path)

        if not valid:

            return OCRResult(
                success=False,
                error=reason
            )

        temp_path = None

        try:

            processed = self._preprocess_image(image_path)

            if processed is None:

                return OCRResult(
                    success=False,
                    error="Could not preprocess image"
                )

            cv2 = _import_cv2()

            with tempfile.NamedTemporaryFile(
                suffix=".png",
                delete=False
            ) as tmp:

                temp_path = tmp.name

                cv2.imwrite(temp_path, processed)

            with self._active_guard():
                ocr_instance = self._ensure_ocr()
                result = ocr_instance.ocr(temp_path)

            lines = []
            confidences = []

            try:

                # --------------------------------------------------
                # PaddleOCR v5 parser
                # --------------------------------------------------

                if result and isinstance(result, list):

                    for page in result:

                        if not isinstance(page, dict):
                            continue

                        texts = page.get("rec_texts", [])
                        scores = page.get("rec_scores", [])

                        for idx, text in enumerate(texts):

                            try:

                                text = str(text).strip()

                                if not text:
                                    continue

                                conf = 0.0

                                if idx < len(scores):

                                    try:
                                        conf = float(scores[idx])
                                    except Exception:
                                        conf = 0.0

                                lines.append(text)
                                confidences.append(conf)

                            except Exception:
                                continue

                full_text = "\n".join(lines)

                avg_conf = (
                    sum(confidences) / len(confidences)
                    if confidences else 0.0
                )

                if not full_text.strip():

                    return OCRResult(
                        text="",
                        confidence=0.0,
                        pages=1,
                        success=False,
                        error="No readable text detected"
                    )

                return OCRResult(
                    text=full_text,
                    confidence=avg_conf,
                    pages=1,
                    success=True,
                )

            except Exception as e:

                return OCRResult(
                    success=False,
                    error=f"OCR parsing failed: {e}"
                )

        except Exception as e:

            return OCRResult(
                success=False,
                error=str(e)
            )

        finally:

            try:

                if temp_path and os.path.exists(temp_path):

                    os.remove(temp_path)

            except Exception:
                pass

    # ------------------------------------------------------------------
    # PDF OCR
    # ------------------------------------------------------------------

    def _get_pdf_page_count(self, pdf_path: str) -> Optional[int]:
        try:
            from pypdf import PdfReader

            return len(PdfReader(pdf_path).pages)
        except Exception:
            return None

    def _extract_from_pdf(self, pdf_path: str) -> OCRResult:

        try:
            convert_from_path = _import_pdf2image_convert()
            total_pages = self._get_pdf_page_count(pdf_path)

            if total_pages == 0:
                return OCRResult(
                    success=False,
                    error="PDF has no readable pages",
                    total_pages=0,
                )

            pages_limit = (
                min(total_pages, self._max_pdf_pages)
                if total_pages is not None
                else self._max_pdf_pages
            )
            truncated = total_pages is not None and total_pages > self._max_pdf_pages

            all_text = []
            all_conf = []
            processed_pages = 0

            for start_page in range(1, pages_limit + 1, self._pdf_batch_size):
                end_page = min(pages_limit, start_page + self._pdf_batch_size - 1)
                batch_pages = convert_from_path(
                    pdf_path,
                    dpi=self._pdf_dpi,
                    first_page=start_page,
                    last_page=end_page,
                )
                if not batch_pages:
                    break

                for page in batch_pages:
                    processed_pages += 1
                    temp_path = None
                    try:
                        with tempfile.NamedTemporaryFile(
                            suffix=".png",
                            delete=False
                        ) as tmp:
                            temp_path = tmp.name
                            page.save(temp_path)

                        result = self._extract_from_image(temp_path)
                        if result.success:
                            all_text.append(result.text)
                            all_conf.append(result.confidence)
                    finally:
                        try:
                            if temp_path and os.path.exists(temp_path):
                                os.remove(temp_path)
                        except Exception:
                            pass

                if len(batch_pages) < (end_page - start_page + 1):
                    break

            if processed_pages == 0:
                return OCRResult(
                    success=False,
                    error="PDF has no readable pages",
                    total_pages=total_pages or 0,
                )

            full_text = "\n\n".join(all_text)
            if truncated and full_text:
                full_text += (
                    f"\n\n[Truncated OCR: processed {processed_pages} of {total_pages} pages "
                    f"(limit={self._max_pdf_pages})]"
                )

            avg_conf = (
                sum(all_conf) / len(all_conf)
                if all_conf else 0.0
            )

            success = bool(full_text.strip())

            return OCRResult(
                text=full_text,
                confidence=avg_conf,
                pages=processed_pages,
                success=success,
                error="" if success else "No readable text detected",
                truncated=truncated,
                total_pages=total_pages if total_pages is not None else processed_pages,
            )

        except Exception as e:

            return OCRResult(
                success=False,
                error=str(e)
            )


_SHARED_OCR_LOCK = threading.Lock()
_SHARED_OCR_ENGINE: Optional[OCREngine] = None


def get_ocr_engine() -> OCREngine:
    """Return the shared lazy-initialized OCREngine instance."""
    global _SHARED_OCR_ENGINE
    with _SHARED_OCR_LOCK:
        if _SHARED_OCR_ENGINE is None:
            _SHARED_OCR_ENGINE = OCREngine()
        return _SHARED_OCR_ENGINE


def reset_ocr_engine() -> None:
    """Unload and clear the shared OCREngine instance (for shutdown/tests)."""
    global _SHARED_OCR_ENGINE
    with _SHARED_OCR_LOCK:
        if _SHARED_OCR_ENGINE is not None:
            _SHARED_OCR_ENGINE.shutdown()
            _SHARED_OCR_ENGINE = None