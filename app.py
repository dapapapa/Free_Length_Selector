# ============================================================
# File: app.py
# FINAL PRODUCTION VERSION — CLEAN, STABLE, AUTO STACK MODE
# ============================================================
from typing import List, Tuple, Dict
from flask import Flask, render_template, request, send_file, abort
from io import BytesIO
import math

from utils import get_sku_from_form, TOLERANCE_RATE
from selection import (
    dp_select_tiles,
    greedy_fallback,
    balanced_fallback,
    AllTile,
)
from stacking import build_stacked_tiles, stack_aware_selection
from pdf_generator import generate_pdf_bytes

# Flask setup
app = Flask(__name__, template_folder="templates", static_folder="static")

# Types
ChosenEntry = Tuple[float, int, str, float]      # (value, qty, tag, m2)
RemainingStockEntry = Tuple[float, int]          # (length_m, qty)


# ============================================================
#   PARSERS FOR FORM INPUT
# ============================================================

def parse_full_crates() -> Tuple[List[Tuple[float, int]], float]:
    crate_m2_list = request.form.getlist("crate_m2[]")
    crate_qty_list = request.form.getlist("crate_quantity[]")

    crates = []
    total = 0.0

    for m2_str, qty_str in zip(crate_m2_list, crate_qty_list):
        try:
            m2 = float(m2_str)
            qty = int(qty_str)
            if m2 <= 0 or qty <= 0:
                continue
        except:
            continue

        crates.append((m2, qty))
        total += m2 * qty

    return crates, total


def parse_individual_tiles() -> List[Tuple[float, int]]:
    lengths = request.form.getlist("tile_length[]")
    qtys = request.form.getlist("tile_quantity[]")

    tiles = []
    for l, q in zip(lengths, qtys):
        try:
            lf = float(l)
            qi = int(q)
            if lf <= 0 or qi <= 0:
                continue
        except:
            continue
        tiles.append((lf, qi))

    return tiles


def parse_stacks_from_form() -> List[List[Tuple[float, int]]]:
    stacks = []
    pallet_idx = 0

    while True:
        length_key = f"pallet_{pallet_idx}_length[]"
        qty_key = f"pallet_{pallet_idx}_qty[]"

        lengths = request.form.getlist(length_key)
        qtys = request.form.getlist(qty_key)

        if not lengths:
            break

        layers = []
        for l, q in zip(lengths, qtys):
            try:
                lf = float(l)
                qi = int(q)
                if lf > 0 and qi > 0:
                    layers.append((lf, qi))
            except:
                continue

        if layers:
            stacks.append(layers)

        pallet_idx += 1

    return stacks


# ============================================================
#   ROUTES
# ============================================================

@app.route("/")
def form():
    return render_template("form.html")


@app.route("/process", methods=["POST"])
def process():
    try:
        m2_needed = float(request.form.get("m2_ordered", "0"))
        tile_width = float(request.form.get("tile_width", "0"))
    except ValueError:
        abort(400, "Invalid numeric input for order or tile width.")

    if tile_width <= 0:
        abort(400, "Tile width must be a positive number.")

    order_number = request.form.get("shipment_number", "").strip() or "UNKNOWN"
    mix_mode = request.form.get("mix_mode", "auto")
    sku = get_sku_from_form(request)

    # ---------------- FULL CRATES ----------------
    crate_m2_list = request.form.getlist("crate_m2[]")
    crate_qty_list = request.form.getlist("crate_quantity[]")
    full_crates: List[Tuple[float, int]] = []
    total_m2_in_crates = 0.0

    for crate_m2, crate_qty in zip(crate_m2_list, crate_qty_list):
        try:
            crate_m2_f = float(crate_m2)
            crate_qty_i = int(crate_qty)
            if crate_m2_f <= 0 or crate_qty_i <= 0:
                continue
        except ValueError:
            continue
        full_crates.append((crate_m2_f, crate_qty_i))
        total_m2_in_crates += crate_m2_f * crate_qty_i

    # ---------------- LOOSE TILES ----------------
    lengths = request.form.getlist("tile_length[]")
    qtys = request.form.getlist("tile_quantity[]")
    individual_tiles: List[Tuple[float, int]] = []
    for length, qty in zip(lengths, qtys):
        try:
            length_f = float(length)
            qty_i = int(qty)
            if length_f <= 0 or qty_i <= 0:
                continue
        except ValueError:
            continue
        individual_tiles.append((length_f, qty_i))

    # ---------------- STACKED PALLETS ----------------
    # Collect pallet rows named pallet_0_length[] etc.
    pallet_tiles: List[Tuple[float, int]] = []

    for key in request.form.keys():
        if key.startswith("pallet_") and key.endswith("_length[]"):
            pallet_index = key.split("_")[1]
            lengths_p = request.form.getlist(f"pallet_{pallet_index}_length[]")
            qtys_p = request.form.getlist(f"pallet_{pallet_index}_qty[]")

            for L, Q in zip(lengths_p, qtys_p):
                try:
                    Lf = float(L)
                    Qf = int(Q)
                    if Lf > 0 and Qf > 0:
                        pallet_tiles.append((Lf, Qf))
                except:
                    pass

    using_stack_mode = len(pallet_tiles) > 0

    # Combine loose tiles + pallet tiles
    combined_tiles = individual_tiles + pallet_tiles

    # ---------------- EXPAND ALL TILES INTO SINGLE LIST ----------------
    all_tiles: List[AllTile] = []
    unique_idx = 0
    for length_m, qty in combined_tiles:
        for _ in range(qty):
            l_mm = int(round(length_m * 1000))
            all_tiles.append((l_mm, unique_idx, length_m))
            unique_idx += 1

    # ---------------- TILE SELECTION ----------------
    required_lm = (m2_needed - total_m2_in_crates) / tile_width

    chosen_individual_raw: List[Tuple[float, int]] = []  # (length_m, count)
    m2_used_individual = 0.0

    if required_lm > 0 and all_tiles:
        target_mm = int(round(required_lm * 1000))
        max_tile_mm = max(l_mm for l_mm, _u, _l in all_tiles)

        dp_indices, dp_sum_mm = dp_select_tiles(all_tiles, required_lm, max_tile_mm)

        if using_stack_mode:
            chosen_indices, best_sum_mm = balanced_fallback(all_tiles, required_lm)
        else:
            use_balanced = (mix_mode == "balanced")
            if dp_indices:
                used_lengths = set(all_tiles[idx][2] for idx in dp_indices)
                if len(used_lengths) <= 1 and use_balanced:
                    dp_indices = None

            if dp_indices and not use_balanced:
                chosen_indices = dp_indices
                best_sum_mm = dp_sum_mm or 0
            else:
                chosen_indices, best_sum_mm = balanced_fallback(all_tiles, required_lm)
                if best_sum_mm < target_mm:
                    chosen_indices, best_sum_mm = greedy_fallback(all_tiles, required_lm)

        # Count chosen tiles
        chosen_struct: Dict[float, int] = {}
        for idx in chosen_indices:
            l_mm, _u, length_m = all_tiles[idx]
            chosen_struct[length_m] = chosen_struct.get(length_m, 0) + 1

        chosen_individual_raw = [(length, qty) for length, qty in chosen_struct.items()]
        m2_used_individual = sum(length * qty * tile_width for length, qty in chosen_individual_raw)

    # ---------------- GROUPED PDF OUTPUT ----------------
    chosen_output_for_pdf: List[ChosenEntry] = []

    # 1. Full crates
    for area_m2, qty in full_crates:
        chosen_output_for_pdf.append((area_m2, qty, "full", area_m2 * qty))

    # 2. Grouped selected tiles
    for length, qty in sorted(chosen_individual_raw, reverse=True):
        total_m2 = length * qty * tile_width
        chosen_output_for_pdf.append((length, qty, "individual", total_m2))

    # ---------------- REMAINING STOCK ----------------
    # Build count of original combined stock
    stock_map: Dict[float, int] = {}
    for L, Q in combined_tiles:
        stock_map[L] = stock_map.get(L, 0) + Q

    # Subtract used tiles
    for length, qty in chosen_individual_raw:
        stock_map[length] -= qty
        if stock_map[length] < 0:
            stock_map[length] = 0

    remaining_stock = [(L, Q) for L, Q in stock_map.items() if Q > 0]
    remaining_stock.sort(reverse=True)

    total_m2_back_to_stock = sum(L * Q * tile_width for L, Q in remaining_stock)

    # ---------------- TOTALS ----------------
    m2_used = total_m2_in_crates + m2_used_individual
    free_m2 = max(0.0, m2_used - m2_needed)
    free_pct = (free_m2 / m2_used * 100.0) if m2_used > 0 else 0.0

    allowed_max = m2_needed * (1 + TOLERANCE_RATE)
    tolerance_exceeded = max(0.0, m2_used - allowed_max)

    # ---------------- GENERATE PDF ----------------
    pdf_buf = generate_pdf_bytes(
        order_number=order_number,
        sku=sku,
        m2_needed=m2_needed,
        total_m2_in_crates=total_m2_in_crates,
        m2_used=m2_used,
        free_m2=free_m2,
        free_pct=free_pct,
        tolerance_exceeded=tolerance_exceeded,
        chosen_output=chosen_output_for_pdf,
        remaining_stock=remaining_stock,
        mix_mode=mix_mode,
        m2_used_full=total_m2_in_crates,
        m2_used_individual=m2_used_individual,
        total_m2_back_to_stock=total_m2_back_to_stock,
    )

    # ---------------- SEND FILE ----------------
    safe_sku_part = f"_SKU-{sku}" if sku else ""
    filename = f"Pick_Sheet_{order_number}{safe_sku_part}.pdf"
    return send_file(pdf_buf, as_attachment=True, download_name=filename, mimetype="application/pdf")



# ============================================================
#   MAIN
# ============================================================
if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
