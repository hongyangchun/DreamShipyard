"""
Pure-Python parametric hull surface & cross-section evaluator.

Evaluates smooth, watertight hull lines from the 17 bulkhead stations defined in
`shared/ship_spec.json` using monotone cubic Hermite (PCHIP) longitudinal fairing
and analytical naval cross-sections (deadrise, bilge fullness, tumblehome).

This module MUST NOT import `bpy` or `bmesh`.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from ship_spec import clamp, lerp, load_ship_spec


@dataclass(frozen=True)
class StationParams:
    """Interpolated hull cross-section parameters at a given longitudinal X (mm)."""

    x_mm: float
    z_keel_mm: float
    z_rabbet_mm: float
    half_beam_mm: float
    z_max_beam_mm: float
    gunwale_half_beam_mm: float
    z_sheer_mm: float
    bilge_fullness: float
    camber_mm: float


def _pchip_slopes(xs: list[float], ys: list[float]) -> list[float]:
    """Compute monotone-preserving cubic Hermite tangents (Fritsch-Carlson)."""
    n = len(xs)
    if n < 2:
        return [0.0] * n
    h = [xs[i + 1] - xs[i] for i in range(n - 1)]
    d = [(ys[i + 1] - ys[i]) / h[i] for i in range(n - 1)]
    m = [0.0] * n
    for i in range(1, n - 1):
        if d[i - 1] * d[i] > 0.0:
            w1 = 2.0 * h[i] + h[i - 1]
            w2 = h[i] + 2.0 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
        else:
            m[i] = 0.0

    # End slopes clamped to preserve monotonicity
    m[0] = ((2.0 * h[0] + h[1]) * d[0] - h[0] * d[1]) / (h[0] + h[1]) if n > 2 else d[0]
    if m[0] * d[0] <= 0.0:
        m[0] = 0.0
    elif abs(m[0]) > 3.0 * abs(d[0]):
        m[0] = 3.0 * d[0]

    m[-1] = ((2.0 * h[-1] + h[-2]) * d[-1] - h[-1] * d[-2]) / (h[-1] + h[-2]) if n > 2 else d[-1]
    if m[-1] * d[-1] <= 0.0:
        m[-1] = 0.0
    elif abs(m[-1]) > 3.0 * abs(d[-1]):
        m[-1] = 3.0 * d[-1]
    return m


def _eval_pchip(xs: list[float], ys: list[float], slopes: list[float], x: float) -> float:
    """Evaluate monotone cubic Hermite spline at `x` (ascending `xs`)."""
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    lo = 0
    hi = len(xs) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if xs[mid] <= x:
            lo = mid
        else:
            hi = mid
    h = xs[hi] - xs[lo]
    t = (x - xs[lo]) / h
    t2 = t * t
    t3 = t2 * t
    h00 = 2.0 * t3 - 3.0 * t2 + 1.0
    h10 = t3 - 2.0 * t2 + t
    h01 = -2.0 * t3 + 3.0 * t2
    h11 = t3 - t2
    return h00 * ys[lo] + h10 * h * slopes[lo] + h01 * ys[hi] + h11 * h * slopes[hi]


class HullLines:
    """Parametric evaluator for the Obsidian Pearl hull surface (all units mm)."""

    def __init__(self, spec: dict[str, Any] | None = None) -> None:
        self.spec = spec if spec is not None else load_ship_spec()
        self.principal = self.spec["principalDimensionsMm"]
        self.keel_spec = self.spec["hullLines"]["keel"]
        self.stern_spec = self.spec["sternCastle"]
        self.raw_stations = list(self.spec["hullLines"]["stations"])

        # Build ascending-X control points including aft transom & forward stem closure
        self.x_stern_aft = float(self.principal["xSternpostAft"])
        self.x_stem_fore = float(self.principal["xStempostFore"])
        self.keel_half_thick = 0.5 * float(self.keel_spec["thicknessMm"])

        pts = self._build_control_points()
        self._xs = [p.x_mm for p in pts]
        self._fields: dict[str, tuple[list[float], list[float]]] = {}
        for field_name in (
            "z_keel_mm",
            "z_rabbet_mm",
            "half_beam_mm",
            "z_max_beam_mm",
            "gunwale_half_beam_mm",
            "z_sheer_mm",
            "bilge_fullness",
            "camber_mm",
        ):
            vals = [getattr(p, field_name) for p in pts]
            self._fields[field_name] = (vals, _pchip_slopes(self._xs, vals))

    def _build_control_points(self) -> list[StationParams]:
        """Construct ascending-X fairing table from aft transom through bow stem."""
        ordered = sorted(self.raw_stations, key=lambda s: float(s["xMm"]))
        pts: list[StationParams] = []

        # Aft closure at sternpost / transom junction
        aft_st = ordered[0]
        pts.append(
            StationParams(
                x_mm=self.x_stern_aft,
                z_keel_mm=float(aft_st["zKeelMm"]),
                z_rabbet_mm=138.0,
                half_beam_mm=float(self.stern_spec["transomBottomHalfWidthMm"]) * 0.72,
                z_max_beam_mm=184.0,
                gunwale_half_beam_mm=float(self.stern_spec["transomTopHalfWidthMm"]) * 0.88,
                z_sheer_mm=float(self.stern_spec["transomTopZMm"]),
                bilge_fullness=0.22,
                camber_mm=1.8,
            )
        )

        for st in ordered:
            pts.append(
                StationParams(
                    x_mm=float(st["xMm"]),
                    z_keel_mm=float(st["zKeelMm"]),
                    z_rabbet_mm=float(st["zRabbetMm"]),
                    half_beam_mm=float(st["halfBeamMm"]),
                    z_max_beam_mm=float(st["zMaxBeamMm"]),
                    gunwale_half_beam_mm=float(st["gunwaleHalfBeamMm"]),
                    z_sheer_mm=float(st["zSheerMm"]),
                    bilge_fullness=float(st["bilgeFullness"]),
                    camber_mm=float(st["camberMm"]),
                )
            )

        # Intermediate bow curve station between BH-01 (+330) and stempost (+380)
        pts.append(
            StationParams(
                x_mm=360.0,
                z_keel_mm=104.0,
                z_rabbet_mm=114.0,
                half_beam_mm=13.5,
                z_max_beam_mm=174.0,
                gunwale_half_beam_mm=14.0,
                z_sheer_mm=218.5,
                bilge_fullness=0.24,
                camber_mm=1.0,
            )
        )

        # Forward stem cutwater closure (exact X = +380.0)
        pts.append(
            StationParams(
                x_mm=self.x_stem_fore,
                z_keel_mm=176.0,
                z_rabbet_mm=180.0,
                half_beam_mm=self.keel_half_thick * 0.6,
                z_max_beam_mm=200.0,
                gunwale_half_beam_mm=self.keel_half_thick * 0.55,
                z_sheer_mm=220.0,
                bilge_fullness=0.18,
                camber_mm=0.2,
            )
        )
        return pts

    def params_at_x(self, x_mm: float) -> StationParams:
        """Evaluate smoothly faired cross-section parameters at `x_mm`."""
        x_clamped = clamp(x_mm, self._xs[0], self._xs[-1])

        def ev(name: str) -> float:
            vals, slopes = self._fields[name]
            return _eval_pchip(self._xs, vals, slopes, x_clamped)

        return StationParams(
            x_mm=x_clamped,
            z_keel_mm=ev("z_keel_mm"),
            z_rabbet_mm=ev("z_rabbet_mm"),
            half_beam_mm=max(0.0, ev("half_beam_mm")),
            z_max_beam_mm=ev("z_max_beam_mm"),
            gunwale_half_beam_mm=max(0.0, ev("gunwale_half_beam_mm")),
            z_sheer_mm=ev("z_sheer_mm"),
            bilge_fullness=clamp(ev("bilge_fullness"), 0.15, 0.90),
            camber_mm=max(0.0, ev("camber_mm")),
        )

    def half_breadth_from_params(self, p: StationParams, z_mm: float) -> float:
        """Compute starboard/port half-breadth y >= 0 (mm) at elevation `z_mm`."""
        if z_mm <= p.z_rabbet_mm:
            return min(self.keel_half_thick, p.half_beam_mm)

        z_max = max(p.z_rabbet_mm + 4.0, min(p.z_max_beam_mm, p.z_sheer_mm - 6.0))
        y_base = min(self.keel_half_thick, p.half_beam_mm)

        if z_mm <= z_max:
            u = clamp((z_mm - p.z_rabbet_mm) / max(1e-6, z_max - p.z_rabbet_mm), 0.0, 1.0)
            # Combine hollow garboard deadrise with full rounded bilge shoulder
            # Higher bilge_fullness -> rounder midship bilge; lower -> wineglass / sharp entry
            power = lerp(1.55, 0.52, p.bilge_fullness)
            hollow = 0.16 * (1.0 - p.bilge_fullness) * math.sin(math.pi * u) * (1.0 - u)
            curve = clamp((u ** power) - hollow, 0.0, 1.0)
            # Smooth shoulder arriving tangentially at max beam (u=1)
            smooth_shoulder = math.sin(0.5 * math.pi * curve)
            shape = lerp(curve, smooth_shoulder, 0.55)
            return y_base + (p.half_beam_mm - y_base) * shape

        # Above max beam: authentic galleon tumblehome curving smoothly to gunwale sheer
        v = clamp((z_mm - z_max) / max(1e-6, p.z_sheer_mm - z_max), 0.0, 1.0)
        # Cosine S-curve keeps vertical tangent at z_max and graceful inward curve to rail
        tumble = 0.5 * (1.0 - math.cos(math.pi * v))
        return lerp(p.half_beam_mm, p.gunwale_half_beam_mm, tumble)

    def half_breadth_at(self, x_mm: float, z_mm: float) -> float:
        """Evaluate hull half-breadth y (mm) at longitudinal `x_mm` and vertical `z_mm`."""
        return self.half_breadth_from_params(self.params_at_x(x_mm), z_mm)

    def section_profile(
        self,
        x_mm: float,
        num_samples: int = 28,
        include_centerline_bottom: bool = True,
    ) -> list[tuple[float, float]]:
        """Return ordered (y_mm, z_mm) starboard-half profile points from keel to sheer."""
        p = self.params_at_x(x_mm)
        pts: list[tuple[float, float]] = []
        if include_centerline_bottom:
            pts.append((0.0, p.z_rabbet_mm))
        for i in range(num_samples):
            t = i / max(1, num_samples - 1)
            # Slightly denser clustering near bilge turn & top sheer
            s = 0.5 * (1.0 - math.cos(math.pi * t))
            z = lerp(p.z_rabbet_mm, p.z_sheer_mm, s)
            y = self.half_breadth_from_params(p, z)
            pts.append((y, z))
        return pts

    def waterline_curve(
        self,
        z_waterline_mm: float,
        num_x: int = 96,
    ) -> list[tuple[float, float]]:
        """Return (x_mm, half_breadth_mm) along a horizontal waterline plane."""
        pts: list[tuple[float, float]] = []
        for i in range(num_x):
            t = i / max(1, num_x - 1)
            x = lerp(self.x_stern_aft, self.x_stem_fore, t)
            p = self.params_at_x(x)
            if z_waterline_mm < p.z_rabbet_mm or z_waterline_mm > p.z_sheer_mm:
                continue
            y = self.half_breadth_from_params(p, z_waterline_mm)
            pts.append((x, y))
        return pts

    def loft_grid(
        self,
        num_x: int = 72,
        num_z: int = 26,
    ) -> list[list[tuple[float, float, float]]]:
        """Return a structured 3D surface grid of (x_mm, y_mm, z_mm) for the port (+Y) side.

        Station X values are sampled densely at bow and stern for crisp curvature while
        including the exact sternpost and stempost endpoints.
        """
        xs: list[float] = []
        for i in range(num_x):
            t = i / max(1, num_x - 1)
            # Cosine clustering gives extra fidelity at bow entry & stern run
            s = 0.5 * (1.0 - math.cos(math.pi * t))
            xs.append(lerp(self.x_stern_aft, self.x_stem_fore, s))

        grid: list[list[tuple[float, float, float]]] = []
        for x in xs:
            p = self.params_at_x(x)
            col: list[tuple[float, float, float]] = []
            for j in range(num_z):
                u = j / max(1, num_z - 1)
                z = lerp(p.z_rabbet_mm, p.z_sheer_mm, u)
                y = self.half_breadth_from_params(p, z)
                col.append((x, y, z))
            grid.append(col)
        return grid

    def max_beam_mm(self) -> float:
        """Compute exact evaluated maximum hull beam across all stations (mm)."""
        peak = 0.0
        for i in range(201):
            x = lerp(self.x_stern_aft, self.x_stem_fore, i / 200.0)
            p = self.params_at_x(x)
            peak = max(peak, 2.0 * p.half_beam_mm)
        return peak
