from aster_core.construction_catalogues import (
    load_stair_system_catalogue,
    load_wall_system_catalogue,
)


def test_wall_catalogue_contains_structural_and_hybrid_alternatives():
    walls = load_wall_system_catalogue()
    assert len(walls) == 25
    assert "double-shell-reinforced-core" in walls
    assert "printed-infill-rc-frame" in walls
    assert "printed-nonbearing-partition" in walls
    assert all(option.evidence_requirements for option in walls.values())


def test_stair_catalogue_contains_conventional_precast_and_printed_options():
    stairs = load_stair_system_catalogue()
    assert len(stairs) == 15
    assert "cast-in-situ-stair" in stairs
    assert "precast-straight-flight" in stairs
    assert "printed-permanent-formwork-stair" in stairs
    assert "direct-printed-stair" in stairs
