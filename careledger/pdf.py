"""PDFium is not thread-safe (pypdfium2 says so; two threads rendering at once crashed the interpreter in
review). Every use of pypdfium2 in the app — open, render, close — holds PDFIUM_LOCK."""
import threading

PDFIUM_LOCK = threading.Lock()
