"""
BrainDock stable ID generation.

Format:  bd_YYYYMMDD_<6-char alphanumeric>
Example: bd_20260314_k7mx2q

The date prefix makes IDs human-readable and sortable by creation day.
The random suffix makes same-day collisions astronomically unlikely (36^6 ≈ 2.2B).
"""

from __future__ import annotations

import random
import string
from datetime import date


_CHARS = string.ascii_lowercase + string.digits  # a-z0-9


def new_brain_id() -> str:
    """Generate a new unique BrainDock brain_id."""
    date_part = date.today().strftime("%Y%m%d")
    suffix = "".join(random.choices(_CHARS, k=6))
    return f"bd_{date_part}_{suffix}"


def is_valid_brain_id(value: str) -> bool:
    """Return True if *value* matches the bd_YYYYMMDD_xxxxxx format."""
    parts = value.split("_")
    if len(parts) != 3:
        return False
    prefix, date_part, suffix = parts
    return (
        prefix == "bd"
        and len(date_part) == 8
        and date_part.isdigit()
        and len(suffix) == 6
        and all(c in _CHARS for c in suffix)
    )
