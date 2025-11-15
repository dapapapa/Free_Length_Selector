# file: pdf_generator.py
from io import BytesIO
import datetime
from math import ceil
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

# ============================================================
#                     PDF BUILDER
# ============================================================

class PDFBuilder:
    """
    One-page PDF generator with automatic condensed mode.
    Uses two-column layout only when single column won't fit.
    Dividers sit tightly under headers using half-line offsets.
    """

    def __init__(self):
        self.buf = BytesIO()
        self.c = canvas.Canvas(self.buf, pagesize=A4)
        self.width, self.height = A4

        # Layout
        self.margin_left = 35
        self.margin_right = 560
        self.bottom_safety = 45
        self.y = self.height - 45

        # Spacing
        self.normal_line_height = 16
        self.condensed_line_height = 12
        self.line_height = self.normal_line_height

        self.normal_font = 11
        self.condensed_font = 9
        self.current_font_size = self.normal_font

        self.condensed_mode = False

        # Two-column x-positions
        self.col1_x = self.margin_left
        self.col2_x = self.margin_left + 260

    # ------------------------ spacing ------------------------

    def _enable_condensed(self):
        if not self.condensed_mode:
            self.condensed_mode = True
            self.line_height = self.condensed_line_height
            self.current_font_size = self.condensed_font

    def newline(self, count=1):
        self.y -= self.line_height * count
        if self.y < 85:
            self._enable_condensed()  # why: save space near bottom
        if self.y < 35:
            self.y += 25  # why: keep single-page invariant

    def lines_available(self) -> int:
        return max(0, int((self.y - self.bottom_safety) // self.line_height))

    # ------------------------ writing ------------------------

    def write(self, text, font="Helvetica", size=None, x=None):
        if size is None:
            size = self.current_font_size
        if x is None:
            x = self.margin_left
        self.c.setFont(font, size)
        self.c.drawString(x, self.y, text)
        self.newline(1)

    def write_bold(self, text, size=None, x=None):
        if size is None:
            size = self.current_font_size + 1
        self.write(text, font="Helvetica-Bold", size=size, x=x)

    def write_header(self, text):
        self.c.setFont("Helvetica-Bold", 16)
        self.c.drawString(self.margin_left, self.y, text)
        self.newline(1)

    def write_divider(self, y_offset: float = 0.0):
        """Draw a divider at current y + offset (no newline)."""
        y = self.y + y_offset
        self.c.line(self.margin_left, y, self.margin_right, y)

    def draw_divider_below_headings(self):
        """
        Tight divider just under headings.
        why: keep visual grouping with minimal vertical waste.
        """
        self.write_divider(self.line_height * 0.5)
        self.y -= self.line_height * 0.25  # tiny gap before first row

    # ------------------------ tables -------------------------

    def table_header(self, col1, col2, col3):
        # First header line
        self.write_bold(col1)
        # Other headings aligned to same baseline
        self.c.drawString(170, self.y + self.line_height, col2)
        self.c.drawString(260, self.y + self.line_height, col3)
        # Tight divider directly below headings (half-line down)
        self.draw_divider_below_headings()

    def table_row(self, col1, col2, col3):
        self.write(col1)
        self.c.drawString(170, self.y + self.line_height, str(col2))
        self.c.drawString(260, self.y + self.line_height, str(col3))
        self.newline(1)

    def write_two_column_table(self, rows, title):
        """rows = [(length_str, qty, m2_str), ...]"""
        self.write_bold(title, size=self.current_font_size + 1)

        # Headings
        self.write_bold("Length (m)", x=self.col1_x)
        self.c.drawString(self.col1_x + 110, self.y + self.line_height, "Qty")
        self.c.drawString(self.col1_x + 165, self.y + self.line_height, "m²")

        # Tight divider under headings
        self.draw_divider_below_headings()

        start_y = self.y
        half = (len(rows) + 1) // 2
        col1_rows = rows[:half]
        col2_rows = rows[half:]

        # Column 1
        self.y = start_y
        for length, qty, m2 in col1_rows:
            self.write(length, x=self.col1_x)
            self.c.drawString(self.col1_x + 110, self.y + self.line_height, str(qty))
            self.c.drawString(self.col1_x + 165, self.y + self.line_height, m2)
            self.newline(1)

        # Column 2
        self.y = start_y
        for length, qty, m2 in col2_rows:
            self.write(length, x=self.col2_x)
            self.c.drawString(self.col2_x + 110, self.y + self.line_height, str(qty))
            self.c.drawString(self.col2_x + 165, self.y + self.line_height, m2)
            self.newline(1)

        # Move cursor below both columns
        self.y -= 10
        self.newline(1)

    # ------------------- auto layout logic -------------------

    def _predict_lines_single(self, rows_count: int) -> int:
        # title(1) + header/divider(tight ~1) + rows
        return 2 + rows_count

    def _predict_lines_two(self, rows_count: int) -> int:
        # title(1) + header/divider(tight ~1) + ceil(rows/2)
        return 2 + ceil(rows_count / 2)

    def _try_condensed_then(self, lines_needed: int) -> bool:
        if lines_needed <= self.lines_available():
            return True
        if not self.condensed_mode:
            self._enable_condensed()
            if lines_needed <= self.lines_available():
                return True
        return lines_needed <= self.lines_available()

    def render_table_auto(self, rows, title):
        """
        Prefer single column; switch to condensed if needed;
        fall back to two-column if still not fitting.
        """
        n = len(rows)
        if n == 0:
            return

        # Try single column first
        if self._try_condensed_then(self._predict_lines_single(n)):
            self.write_bold(title, size=self.current_font_size + 1)
            self.table_header("Length (m)", "Qty", "m²")
            for length, qty, m2 in rows:
                self.table_row(length, qty, m2)
            return

        # If still not fitting, force condensed and try two columns
        self._enable_condensed()
        self.write_two_column_table(rows, title)

    # ------------------------ output -------------------------

    def output(self):
        self.c.showPage()
        self.c.save()
        self.buf.seek(0)
        return self.buf


# ============================================================
#              FINAL generate_pdf_bytes()
# ============================================================

def generate_pdf_bytes(
    order_number: str,
    sku: str,
    m2_needed: float,
    total_m2_in_crates: float,
    m2_used: float,
    free_m2: float,
    free_pct: float,
    tolerance_exceeded: float,
    chosen_output: list,            # (value, qty, tag, m2)
    remaining_stock: list,          # (length, qty)
    mix_mode: str,
    m2_used_full: float,
    m2_used_individual: float,
    total_m2_back_to_stock: float
) -> BytesIO:
    """
    Generates a one-page PDF; tight dividers under headers.
    Two-column lists used only when single-column won't fit.
    """
    pdf = PDFBuilder()

    # ---------------- HEADER ----------------
    pdf.write_header("Free Length Selection Pack Sheet")
    pdf.write(f"Order Number: {order_number or 'N/A'}", size=12)
    if sku:
        pdf.write(f"SKU: {sku}", size=12)
    pdf.write(f"Date: {datetime.date.today().isoformat()}", size=12)
    pdf.newline(1)

    pdf.write_bold(f"Order Quantity Needed: {m2_needed:.3f} m²", size=12)
    pdf.newline(1)

    # ---------------- FULL CRATES ----------------
    pdf.write_bold("Full Crates Used:", size=13)
    pdf.table_header("m² per Crate", "Qty", "m² total")

    full_found = False
    for value, qty, tag, m2 in chosen_output:
        if tag == "full":
            pdf.table_row(f"{value:.3f}", qty, f"{m2:.3f}")
            full_found = True
    if not full_found:
        pdf.table_row("0", "0", "0")

    pdf.newline(1)

    # ---------------- INDIVIDUAL TILES ----------------
    tile_rows = [
        (f"{value:.3f}", qty, f"{m2:.3f}")
        for value, qty, tag, m2 in chosen_output
        if tag == "individual"
    ]
    if tile_rows:
        pdf.render_table_auto(tile_rows, "Individual Tiles to Complete Order:")

    # ---------------- REMAINING STOCK ----------------
    remaining_rows = [
        (f"{length:.3f}", qty, f"{(length * qty):.3f}")
        for length, qty in remaining_stock
    ]
    if remaining_rows:
        pdf.render_table_auto(remaining_rows, "Tiles to Send Back to Stock:")

    # ---------------- TOTALS ----------------
    pdf.write_bold("Totals", size=13)
    pdf.write(f"Total m² from Full Crates: {m2_used_full:.3f}")
    pdf.write(f"Total m² from Individual Tiles: {m2_used_individual:.3f}")
    pdf.write(f"Total m² Used: {m2_used:.3f}")
    pdf.write(f"Free Length Sent: {free_m2:.3f} m² ({free_pct:.2f}%)")
    pdf.write(f"Total m² Returned to Stock: {total_m2_back_to_stock:.3f}")

    if tolerance_exceeded > 0:
        # why: visual alert must stand out
        pdf.write_bold(f"⚠ Tolerance exceeded by {tolerance_exceeded:.3f} m²")

    # ---------------- FOOTER ----------------
    pdf.newline(2)
    pdf.write("Packer Signature: _____________________________", size=12)

    return pdf.output()
