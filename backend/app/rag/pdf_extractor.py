"""Extract page text and block bounds using PyMuPDF."""
import re
import unicodedata

from app.rag.text_processing import Page, normalize


def extract(path, source, *, ocr=False):
    import pymupdf

    with pymupdf.open(path, filetype="pdf") as pdf:
        if pdf.is_encrypted or not pdf.page_count or pdf.page_count > 500:
            raise ValueError("Unsupported regulatory PDF")
        last = source.page_end or pdf.page_count
        if last > pdf.page_count:
            raise ValueError("The reviewed page range is outside the PDF")
        for index in range(source.page_start - 1, last):
            page = pdf[index]
            text = page.get_text()
            if source.source_id == "dz-25-03-fr":
                mid = page.rect.width / 2
                blocks = [b for b in page.get_text("blocks") if b[6] == 0 and 45 < b[1] < 775]
                text = "".join(b[4] for b in sorted(blocks, key=lambda b: (b[0] >= mid, b[1])))
            method = "embedded"
            if ocr and sum(c.isalpha() for c in text) < 60:
                try:
                    text = page.get_text(textpage=page.get_textpage_ocr(language="ara+fra", dpi=180, full=True))
                    method = "ocr_unreviewed"
                except (RuntimeError, ValueError):
                    method = "ocr_failed"
            letters = sum(c.isalpha() for c in text)
            malformed = sum(ord(c) < 32 and c not in "\r\n\t" for c in text)
            arabic = sum("ARABIC" in unicodedata.name(c, "") for c in text if c.isalpha())
            quality = "usable" if (method == "embedded" and letters >= 35 and not malformed and
                        "\ufffd" not in text and (source.language != "ar" or arabic / letters > .45)) else "review_required"
            if source.source_id in {"dz-23-09-ar", "dz-25-03-ar"}:
                quality = "review_required"  # Embedded glyph order reverses multi-digit article numbers.
            printed = None
            last_line = normalize(text.strip().splitlines()[-1]) if text.strip() else ""
            if re.fullmatch(r"[0-9]{1,3}", last_line):
                printed = int(last_line)
            boxes = [list(block[:4]) for block in page.get_text("blocks") if block[6] == 0]
            if "joradp.dz" in source.source_url:
                printed = index + 1  # These reviewed gazettes number physical pages from one.
            yield Page(index + 1, printed, text, method, quality, boxes)
