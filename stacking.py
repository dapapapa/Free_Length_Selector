# ===========================
# File: stacking.py
# ===========================
from typing import List, Tuple

AllTileStacked = Tuple[int, int, float, int]  # (length_mm, uid, length_m, depth)


def build_stacked_tiles(stacks: List[List[Tuple[float, int]]]) -> List[AllTileStacked]:
    """
    stacks: list of pallets; each pallet is list of layers top→bottom:
      [(length_m, qty), ...]
    Returns flat list with depth info: depth=0 is top.
    """
    all_stacked: List[AllTileStacked] = []
    uid = 0
    for pallet_index, pallet in enumerate(stacks):
        for depth, (length_m, qty) in enumerate(pallet):
            for _ in range(qty):
                l_mm = int(round(length_m * 1000))
                all_stacked.append((l_mm, uid, length_m, depth))
                uid += 1
    return all_stacked


def stack_aware_selection(
    all_stacked_tiles: List[AllTileStacked],
    required_lm: float,
    tile_width: float,
    depth_penalty: float = 0.15,
) -> Tuple[List[int], int]:
    """
    Prioritise tiles with small depth (top tiles) and then longer lengths.
    Returns chosen indices into all_stacked_tiles and total length in mm.
    """
    target_mm = int(round(required_lm * 1000))
    if target_mm <= 0 or not all_stacked_tiles:
        return [], 0

    scored = sorted(
        enumerate(all_stacked_tiles),
        key=lambda x: (x[1][3] * depth_penalty, -x[1][0]),
    )

    chosen: List[int] = []
    total = 0
    for idx, (l_mm, _uid, _length_m, _depth) in scored:
        if total >= target_mm:
            break
        chosen.append(idx)
        total += l_mm
    return chosen, total


def visualize_stack(stacks: List[List[Tuple[float, int]]]) -> str:
    """Human-readable stack layout string."""
    lines = []
    for i, pallet in enumerate(stacks, start=1):
        parts = [f"{length:.2f}m×{qty}" for length, qty in pallet]
        lines.append(f"Pallet {i}: " + " | ".join(parts))
    return "\n".join(lines)