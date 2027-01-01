"""
Unified CSV, Excel (.xlsx) & Landscape A4 PDF exporter for SmartSkuli compliance reports.

PDF generation uses a zero-dependency PDF 1.4 tabular renderer (Helvetica / Helvetica-Bold,
burnt-orange header banner, zebra rows, automatic multi-page pagination) so compliance PDFs
render reliably in every viewer without heavy native font/image dependencies.
"""

import csv
import io
from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill


def _pdf_escape(text: object) -> str:
    raw = str(text if text is not None else "")
    replacements = {
        "—": "-",
        "–": "-",
        "’": "'",
        "‘": "'",
        "“": '"',
        "”": '"',
        "•": "*",
        "→": "->",
    }
    for k, v in replacements.items():
        raw = raw.replace(k, v)
    latin = raw.encode("latin-1", errors="replace").decode("latin-1")
    return latin.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _build_landscape_a4_pdf(
    *,
    school_name: str,
    title: str,
    today: str,
    headers: list[str],
    rows: list[list[str]],
) -> bytes:
    """Render a valid multi-page Landscape A4 (842x595 pt) PDF 1.4 report."""
    page_w, page_h = 842.0, 595.0
    margin_x = 32.0
    usable_w = page_w - 2 * margin_x
    col_count = max(1, len(headers))
    col_w = usable_w / col_count
    max_chars = max(8, int(col_w / 4.6))

    rows_per_page = 24
    page_chunks = [
        rows[i : i + rows_per_page] for i in range(0, max(1, len(rows)), rows_per_page)
    ] or [[]]

    page_streams: list[bytes] = []
    total_pages = len(page_chunks)

    for page_idx, chunk in enumerate(page_chunks, start=1):
        cmds: list[str] = []
        # Title & Subtitle
        cmds.append("0.10 0.09 0.08 rg")
        cmds.append(
            f"BT /F2 13 Tf {margin_x:.1f} {page_h - 38:.1f} Td "
            f"({_pdf_escape(f'{school_name} - {title}')}) Tj ET"
        )
        cmds.append("0.44 0.40 0.38 rg")
        meta = f"Generated {today} | Records: {len(rows)} | Page {page_idx} of {total_pages}"
        cmds.append(f"BT /F1 8 Tf {margin_x:.1f} {page_h - 52:.1f} Td ({_pdf_escape(meta)}) Tj ET")

        # Table Header Bar (Burnt Orange #EA580C)
        header_y = page_h - 78.0
        row_h = 18.0
        cmds.append("0.918 0.345 0.047 rg")
        cmds.append(f"{margin_x:.1f} {header_y:.1f} {usable_w:.1f} {row_h:.1f} re f")
        cmds.append("1 1 1 rg")
        for c_idx, h_text in enumerate(headers):
            x = margin_x + c_idx * col_w + 4.0
            cmds.append(
                f"BT /F2 7.5 Tf {x:.1f} {header_y + 5.5:.1f} Td "
                f"({_pdf_escape(h_text[:max_chars])}) Tj ET"
            )

        # Data Rows
        y = header_y - row_h
        for r_idx, row in enumerate(chunk):
            if r_idx % 2 == 1:
                cmds.append("0.98 0.97 0.96 rg")
                cmds.append(f"{margin_x:.1f} {y:.1f} {usable_w:.1f} {row_h:.1f} re f")
            cmds.append("0.90 0.88 0.85 RG 0.4 w")
            cmds.append(f"{margin_x:.1f} {y:.1f} m {margin_x + usable_w:.1f} {y:.1f} l S")
            cmds.append("0.10 0.09 0.08 rg")
            for c_idx, cell in enumerate(row[:col_count]):
                x = margin_x + c_idx * col_w + 4.0
                cmds.append(
                    f"BT /F1 7.5 Tf {x:.1f} {y + 5.5:.1f} Td "
                    f"({_pdf_escape(str(cell)[:max_chars])}) Tj ET"
                )
            y -= row_h

        page_streams.append("\n".join(cmds).encode("latin-1"))

    # Assemble PDF 1.4 objects
    # 1: Catalog, 2: Pages, 3: F1 Helvetica, 4: F2 Helvetica-Bold, then pairs of (Page, Content)
    objects: list[bytes] = []
    page_obj_nums = [5 + i * 2 for i in range(len(page_streams))]

    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    kids = " ".join(f"{n} 0 R" for n in page_obj_nums).encode("ascii")
    objects.append(
        b"<< /Type /Pages /Kids ["
        + kids
        + b"] /Count "
        + str(len(page_streams)).encode("ascii")
        + b" >>"
    )
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")

    for idx, stream in enumerate(page_streams):
        content_num = 6 + idx * 2
        page_dict = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {page_w:.0f} {page_h:.0f}] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
            f"/Contents {content_num} 0 R >>"
        ).encode("ascii")
        objects.append(page_dict)
        content_obj = (
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"\nendstream"
        )
        objects.append(content_obj)

    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]
    for obj_num, body in enumerate(objects, start=1):
        offsets.append(buf.tell())
        buf.write(f"{obj_num} 0 obj\n".encode("ascii"))
        buf.write(body)
        buf.write(b"\nendobj\n")

    xref_pos = buf.tell()
    buf.write(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    buf.write(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.write(f"{off:010d} 00000 n \n".encode("ascii"))
    trailer = f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n"
    buf.write(trailer.encode("ascii"))
    return buf.getvalue()


def render_tabular_export(
    *,
    school_name: str,
    school_slug: str,
    domain: str,
    title: str,
    headers: list[str],
    rows: list[list[str]],
    fmt: str,
) -> tuple[str, str, bytes]:
    today = date.today().isoformat()
    safe_fmt = fmt.lower()

    if safe_fmt == "csv":
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(headers)
        writer.writerows(rows)
        return (
            f"smartskuli-{domain}-{school_slug}-{today}.csv",
            "text/csv; charset=utf-8",
            out.getvalue().encode("utf-8"),
        )

    if safe_fmt == "xlsx":
        wb = Workbook()
        ws = wb.active
        ws.title = domain[:28].title()
        ws.append([f"{school_name} — {title} ({today})"])
        ws.append(headers)
        fill = PatternFill(start_color="EA580C", end_color="EA580C", fill_type="solid")
        font = Font(bold=True, color="FFFFFF")
        for cell in ws[2]:
            cell.fill = fill
            cell.font = font
        for row in rows:
            ws.append(row)
            for cell in ws[ws.max_row]:
                cell.number_format = "@"
        buf = io.BytesIO()
        wb.save(buf)
        return (
            f"smartskuli-{domain}-{school_slug}-{today}.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            buf.getvalue(),
        )

    pdf_bytes = _build_landscape_a4_pdf(
        school_name=school_name,
        title=title,
        today=today,
        headers=headers,
        rows=rows,
    )
    return (
        f"smartskuli-{domain}-{school_slug}-{today}.pdf",
        "application/pdf",
        pdf_bytes,
    )
