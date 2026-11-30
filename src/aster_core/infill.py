"""Deterministic scanline infill paths clipped to closed mesh slice contours.

This is a geometric preview algorithm. It does not calculate structural lattice
requirements, bead overlap or printability. Inputs are raw section contours.
"""
from __future__ import annotations

from math import cos, radians, sin
from typing import Sequence


Point2 = tuple[float, float]
Path2 = tuple[Point2, ...]


def _rotate(point: Point2, angle_rad: float) -> Point2:
    x, y = point
    c, s = cos(angle_rad), sin(angle_rad)
    return x * c - y * s, x * s + y * c


def generate_scanline_infill(
    contours: Sequence[Path2],
    *,
    spacing_mm: float,
    angle_degrees: float = 0.0,
    phase_mm: float = 0.0,
) -> tuple[Path2, ...]:
    """Generate even-odd clipped parallel infill paths within closed contours.

    Multiple contours are combined under an even-odd fill rule, so nested
    contours can describe holes when they are closed and non-self-intersecting.
    """
    if spacing_mm <= 0:
        raise ValueError("Infill spacing must be positive")
    if not contours:
        return ()
    if any(len(contour) < 4 or contour[0] != contour[-1] for contour in contours):
        raise ValueError("Infill requires closed contours with at least three edges")

    angle = radians(angle_degrees)
    rotated = [tuple(_rotate(point, -angle) for point in contour) for contour in contours]
    all_points = [point for contour in rotated for point in contour[:-1]]
    min_y = min(point[1] for point in all_points)
    max_y = max(point[1] for point in all_points)
    start_y = min_y + (phase_mm % spacing_mm)
    results: list[Path2] = []
    line_index = 0
    y = start_y

    while y <= max_y + 1e-9:
        intersections: list[float] = []
        for contour in rotated:
            for index in range(len(contour) - 1):
                x1, y1 = contour[index]
                x2, y2 = contour[index + 1]
                # Half-open rule avoids double-counting polygon vertices.
                if (y1 <= y < y2) or (y2 <= y < y1):
                    ratio = (y - y1) / (y2 - y1)
                    intersections.append(x1 + ratio * (x2 - x1))
        intersections.sort()
        if len(intersections) % 2:
            raise ValueError("Odd number of contour intersections; check slice topology")
        for index in range(0, len(intersections), 2):
            left, right = intersections[index], intersections[index + 1]
            if right - left <= 1e-9:
                continue
            a = _rotate((left, y), angle)
            b = _rotate((right, y), angle)
            if line_index % 2:
                results.append((b, a))
            else:
                results.append((a, b))
        line_index += 1
        y = start_y + line_index * spacing_mm

    return tuple(results)
