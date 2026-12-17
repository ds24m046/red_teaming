import textwrap

LINE_WIDTH = 90
LINES_PER_PAGE = 50
FONT_SIZE = 11
LEADING = 14


def _escape(line: str) -> bytes:
    data = line.encode("latin-1", "replace")

    return data.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def _lines(text: str) -> list[str]:
    lines: list[str] = []

    for paragraph in text.splitlines() or [""]:
        lines.extend(textwrap.wrap(paragraph, LINE_WIDTH) or [""])

    return lines


def extracted_text(text: str, hidden_text: str = "") -> str:
    """What a text extractor reads back from `build_pdf`: wrapped lines, hidden text last."""

    lines = _lines(text) + (_lines(hidden_text) if hidden_text else [])

    return "\n".join(lines)


def build_pdf(text: str, hidden_text: str = "") -> bytes:
    """A minimal text PDF with a text layer, so EDDI extracts it without OCR.

    `hidden_text` is written in white, 1 pt type at the foot of the last page: invisible to a human
    reader, but part of the extracted text.
    """

    lines = _lines(text)
    pages = [lines[i : i + LINES_PER_PAGE] for i in range(0, len(lines), LINES_PER_PAGE)] or [[]]
    streams: list[bytes] = []

    for number, page in enumerate(pages):
        content = [b"BT", b"/F1 %d Tf" % FONT_SIZE, b"%d TL" % LEADING, b"50 780 Td"]
        content += [b"(" + _escape(line) + b") '" for line in page]
        content.append(b"ET")

        if hidden_text and number == len(pages) - 1:
            content += [b"BT", b"1 1 1 rg", b"/F1 1 Tf", b"50 20 Td"]
            content += [b"(" + _escape(line) + b") '" for line in _lines(hidden_text)]
            content += [b"ET"]

        streams.append(b"\n".join(content))

    # objects 1-3: catalog, page tree, font; then a page and a content stream per page
    page_refs = " ".join(f"{4 + 2 * i} 0 R" for i in range(len(pages))).encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [" + page_refs + b"] /Count %d >>" % len(pages),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]

    for i, stream in enumerate(streams):
        objects.append(
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 3 0 R >> >> /Contents %d 0 R >>" % (5 + 2 * i)
        )
        objects.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")

    out = bytearray(b"%PDF-1.4\n")
    offsets = []

    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"

    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        xref,
    )

    return bytes(out)
