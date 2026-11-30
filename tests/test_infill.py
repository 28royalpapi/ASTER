import pytest

from aster_core.infill import generate_scanline_infill


SQUARE = ((0, 0), (100, 0), (100, 100), (0, 100), (0, 0))


def test_scanline_infill_stays_inside_square_contour():
    paths = generate_scanline_infill([SQUARE], spacing_mm=25)
    assert len(paths) == 4
    for path in paths:
        assert len(path) == 2
        assert all(0 <= x <= 100 and 0 <= y <= 100 for x, y in path)
        assert path[0][1] == pytest.approx(path[1][1])


def test_scanline_infill_rotates_paths_by_requested_angle():
    paths = generate_scanline_infill([SQUARE], spacing_mm=25, angle_degrees=90)
    assert paths
    for path in paths:
        assert path[0][0] == pytest.approx(path[1][0])


def test_even_odd_infill_leaves_nested_hole_empty():
    hole = ((25, 25), (75, 25), (75, 75), (25, 75), (25, 25))
    paths = generate_scanline_infill([SQUARE, hole], spacing_mm=25)
    assert paths
    for path in paths:
        y = path[0][1]
        x_mid = (path[0][0] + path[1][0]) / 2
        if 25 < y < 75:
            assert not 25 < x_mid < 75


def test_infill_rejects_open_contours_and_invalid_spacing():
    with pytest.raises(ValueError, match="positive"):
        generate_scanline_infill([SQUARE], spacing_mm=0)
    with pytest.raises(ValueError, match="closed contours"):
        generate_scanline_infill([((0, 0), (1, 0), (1, 1))], spacing_mm=1)
