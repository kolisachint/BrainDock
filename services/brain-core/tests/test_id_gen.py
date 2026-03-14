"""Tests for brain_core.id_gen."""

import re
from datetime import date

import pytest

from brain_core.id_gen import is_valid_brain_id, new_brain_id


def test_format():
    bid = new_brain_id()
    assert re.match(r"^bd_\d{8}_[a-z0-9]{6}$", bid), f"Unexpected format: {bid}"


def test_date_part_is_today():
    bid = new_brain_id()
    date_part = bid.split("_")[1]
    assert date_part == date.today().strftime("%Y%m%d")


def test_uniqueness():
    ids = {new_brain_id() for _ in range(200)}
    assert len(ids) == 200, "Expected all 200 generated IDs to be unique"


def test_is_valid_brain_id_accepts_valid():
    assert is_valid_brain_id("bd_20260314_k7mx2q") is True
    assert is_valid_brain_id("bd_20260101_aaaaaa") is True
    assert is_valid_brain_id("bd_20261231_000000") is True


@pytest.mark.parametrize("bad", [
    "bd_2026_k7mx2q",       # date too short
    "bd_20260314_K7MX2Q",   # uppercase suffix
    "bd_20260314_k7mx2",    # suffix too short
    "20260314_k7mx2q",      # missing prefix
    "bd_20260314_k7mx2q_x", # too many segments
    "",
    "not_an_id",
])
def test_is_valid_brain_id_rejects_invalid(bad: str):
    assert is_valid_brain_id(bad) is False
