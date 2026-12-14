"""
Pure-Python SSOT loader and canonical helpers for DreamShipyard (Obsidian Pearl).

This module MUST NOT import `bpy` or `bmesh`.
All physical quantities in `shared/ship_spec.json` are in millimeters (mm).
"""
from __future__ import annotations

import json
import math
import os
from functools import lru_cache
from typing import Any

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPEC_PATH = os.path.join(PROJECT_DIR, "shared", "ship_spec.json")
BOM_RULES_PATH = os.path.join(PROJECT_DIR, "specs", "bom_rules.json")
RENDERS_SPRINT0_DIR = os.path.join(PROJECT_DIR, "renders", "sprint0")
RENDERS_SPRINT1_DIR = os.path.join(PROJECT_DIR, "renders", "sprint1")
RENDERS_SPRINT2_DIR = os.path.join(PROJECT_DIR, "renders", "sprint2")
RENDERS_SPRINT3_DIR = os.path.join(PROJECT_DIR, "renders", "sprint3")
RENDERS_SPRINT5_DIR = os.path.join(PROJECT_DIR, "renders", "sprint5")
RENDERS_SPRINT6_DIR = os.path.join(PROJECT_DIR, "renders", "sprint6")
BLUEPRINTS_SPRINT1_DIR = os.path.join(PROJECT_DIR, "blueprints", "sprint1")
BLUEPRINTS_SPRINT2_DIR = os.path.join(PROJECT_DIR, "blueprints", "sprint2")
BLUEPRINTS_SPRINT3_DIR = os.path.join(PROJECT_DIR, "blueprints", "sprint3")
BLUEPRINTS_SPRINT5_DIR = os.path.join(PROJECT_DIR, "blueprints", "sprint5")
BLUEPRINTS_SPRINT6_DIR = os.path.join(PROJECT_DIR, "blueprints", "sprint6")
BLUEPRINTS_MASTER_DIR = os.path.join(PROJECT_DIR, "blueprints", "master")
DOCS_DIR = os.path.join(PROJECT_DIR, "docs")
ASSETS_DIR = os.path.join(PROJECT_DIR, "assets")

MM_TO_M = 0.001


def mm_to_m(value_mm: float) -> float:
    """Convert millimeters (SSOT unit) to meters (Blender scene unit)."""
    return float(value_mm) * MM_TO_M


def pt_mm_to_m(x_mm: float, y_mm: float, z_mm: float) -> tuple[float, float, float]:
    """Convert a 3D point from millimeters to meters."""
    return (x_mm * MM_TO_M, y_mm * MM_TO_M, z_mm * MM_TO_M)


def clamp(value: float, lo: float, hi: float) -> float:
    """Clamp `value` to [lo, hi]."""
    return max(lo, min(hi, value))


def smoothstep(edge0: float, edge1: float, x: float) -> float:
    """Hermite smoothstep interpolation in [0, 1]."""
    if edge1 == edge0:
        return 0.0 if x < edge0 else 1.0
    t = clamp((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def lerp(a: float, b: float, t: float) -> float:
    """Linear interpolation between `a` and `b`."""
    return a + (b - a) * t


@lru_cache(maxsize=4)
def load_ship_spec(path: str = SPEC_PATH) -> dict[str, Any]:
    """Load and cache `shared/ship_spec.json`."""
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


@lru_cache(maxsize=4)
def load_bom_rules(path: str = BOM_RULES_PATH) -> dict[str, Any]:
    """Load and cache `specs/bom_rules.json`."""
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def get_stations(spec: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Return the ordered list of 17 bulkhead stations BH-01..BH-17."""
    data = spec if spec is not None else load_ship_spec()
    return data["hullLines"]["stations"]


def get_mast_by_id(mast_id: str, spec: dict[str, Any] | None = None) -> dict[str, Any]:
    """Look up a mast specification dictionary by ID."""
    data = spec if spec is not None else load_ship_spec()
    for mast in data["mastsAndSpars"]["masts"]:
        if mast["id"] == mast_id:
            return mast
    raise KeyError(f"Unknown mast ID: {mast_id}")


def mast_center_x_mm(mast: dict[str, Any], z_mm: float) -> float:
    """Evaluate longitudinal X center (mm) of a raked mast at elevation `z_mm`.

    Positive `rakeDeg` tilts the mast aft (toward -X) as Z increases.
    """
    dz = z_mm - float(mast["stepZMm"])
    rake_rad = math.radians(float(mast["rakeDeg"]))
    return float(mast["stepXMm"]) - dz * math.tan(rake_rad)


def bowsprit_point_mm(bowsprit: dict[str, Any], t: float) -> tuple[float, float]:
    """Evaluate (x_mm, z_mm) along the bowsprit axis for normalized t in [0, 1]."""
    x = lerp(float(bowsprit["stepXMm"]), float(bowsprit["tipXMm"]), t)
    z = lerp(float(bowsprit["stepZMm"]), float(bowsprit["tipZMm"]), t)
    return (x, z)


def deck_z_at_mm(deck: dict[str, Any], x_mm: float, y_mm: float = 0.0, half_beam_mm: float = 90.0) -> float:
    """Evaluate deck elevation (mm) with smooth fore/aft sheer and transverse camber."""
    x0 = float(deck["xStartMm"])
    x1 = float(deck["xEndMm"])
    x_mid = 0.5 * (x0 + x1)
    z_mid = float(deck["zMidMm"])
    z_fore = float(deck["zForeMm"])
    z_aft = float(deck["zAftMm"])
    if x_mm >= x_mid:
        span = max(1e-6, x1 - x_mid)
        u = clamp((x_mm - x_mid) / span, 0.0, 1.0)
        z_center = z_mid + (z_fore - z_mid) * (u * u * (2.0 - u))
    else:
        span = max(1e-6, x_mid - x0)
        u = clamp((x_mid - x_mm) / span, 0.0, 1.0)
        z_center = z_mid + (z_aft - z_mid) * (u * u * (2.0 - u))
    camber = float(deck.get("camberMm", 0.0))
    if half_beam_mm > 1e-6 and camber > 0.0:
        r = clamp(abs(y_mm) / half_beam_mm, 0.0, 1.0)
        return z_center - camber * (r * r)
    return z_center
