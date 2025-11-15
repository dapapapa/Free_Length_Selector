# ===========================
# File: selection.py
# ===========================
from typing import List, Tuple, Optional, Dict

AllTile = Tuple[int, int, float]  # (length_mm, uid, length_m)


def dp_select_tiles(
    all_tiles: List[AllTile],
    required_lm: float,
    max_extra_mm: int,
) -> Tuple[Optional[List[int]], Optional[int]]:
    """Subset-sum-ish DP to minimise oversupply up to max_extra_mm."""
    target_mm = int(round(required_lm * 1000))
    if target_mm <= 0:
        return [], 0
    max_sum_mm = target_mm + max_extra_mm
    dp: Dict[int, List[int]] = {0: []}
    for i, (l_mm, _uid, _l_m) in enumerate(all_tiles):
        for cur_sum in sorted(list(dp.keys()), reverse=True):
            new_sum = cur_sum + l_mm
            if new_sum > max_sum_mm:
                continue
            if new_sum not in dp:
                dp[new_sum] = dp[cur_sum] + [i]
    valid_sums = [s for s in dp.keys() if s >= target_mm]
    if not valid_sums:
        return None, None
    best_sum = min(valid_sums)
    return dp[best_sum], best_sum


def greedy_fallback(all_tiles: List[AllTile], required_lm: float) -> Tuple[List[int], int]:
    """Greedy selection: longest tiles first until requirement met."""
    target_mm = int(round(required_lm * 1000))
    indexed = list(enumerate(all_tiles))
    indexed.sort(key=lambda x: x[1][0], reverse=True)
    chosen: List[int] = []
    total = 0
    for idx, (l_mm, _u, _l_m) in indexed:
        chosen.append(idx)
        total += l_mm
        if total >= target_mm:
            break
    return chosen, total


def balanced_fallback(all_tiles: List[AllTile], required_lm: float) -> Tuple[List[int], int]:
    """Balanced selection: rotate lengths to spread usage."""
    target_mm = int(round(required_lm * 1000))
    if target_mm <= 0:
        return [], 0
    groups: Dict[float, List[Tuple[int, int]]] = {}
    for idx, (l_mm, _uid, length_m) in enumerate(all_tiles):
        groups.setdefault(length_m, []).append((idx, l_mm))
    lengths_sorted = sorted(groups.keys(), reverse=True)
    group_lists: Dict[float, List[Tuple[int, int]]] = {
        lf: list(groups[lf]) for lf in lengths_sorted
    }
    chosen: List[int] = []
    total = 0
    while total < target_mm and any(group_lists[lf] for lf in lengths_sorted):
        for lf in lengths_sorted:
            if not group_lists[lf]:
                continue
            idx, l_mm = group_lists[lf].pop()
            chosen.append(idx)
            total += l_mm
            if total >= target_mm:
                break
    if total < target_mm:
        remaining = [(i, all_tiles[i]) for i in range(len(all_tiles)) if i not in chosen]
        remaining.sort(key=lambda x: x[1][0], reverse=True)
        for idx, (l_mm, _u, _l_m) in remaining:
            chosen.append(idx)
            total += l_mm
            if total >= target_mm:
                break
    return chosen, total