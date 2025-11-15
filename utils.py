# ===========================
# File: utils.py
# ===========================
import re
from flask import abort

TOLERANCE_RATE = 0.003  # 0.3% max oversupply
SKU_REGEX = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def get_sku_from_form(req) -> str:
    """Validate SKU format; empty string if omitted."""
    sku = (req.form.get("sku", "") or "").strip()
    if not sku:
        return ""
    if not SKU_REGEX.match(sku):
        abort(400, "Invalid SKU format. Allowed: letters, numbers, ., _, - (1-64 chars).")
    return sku