import pytest

from aster_core.architectural_elevations import (
    ArchitecturalElevationError,
    generate_four_facade_elevations,
)


def _wall(wall_id,points,facade,openings=None):
    return {
        "id":wall_id,
        "points_mm":points,
        "thickness_mm":225,
        "height_mm":3000,
        "base_offset_mm":0,
        "exterior":True,
        "facade":facade,
        "material":"blockwork-specification-confirmation-pending",
        "load_bearing_status":"unknown",
        "openings":openings or [],
    }


def _project():
    return {
        "schema_version":"1.0.0",
        "project_id":"HOUSE-4-FACADES",
        "units":"mm",
        "building":{
            "storey_confirmation":"multi_storey_confirmed",
            "storeys":[
                {
                    "storey_id":"GF","name":"Ground floor","elevation_mm":0,"height_mm":3000,
                    "walls":[
                        _wall("GF-FRONT",[[0,0],[4000,0]],"front",[
                            {"id":"D1","kind":"door","offset_mm":1000,"width_mm":900,"height_mm":2100,"sill_mm":0},
                            {"id":"W1","kind":"window","offset_mm":2500,"width_mm":1200,"height_mm":1200,"sill_mm":900},
                        ]),
                        _wall("GF-REAR",[[0,5000],[4000,5000]],"rear"),
                        _wall("GF-LEFT",[[0,0],[0,5000]],"left",[
                            {"id":"W2","kind":"window","offset_mm":1500,"width_mm":1000,"height_mm":1000,"sill_mm":1000}
                        ]),
                        _wall("GF-RIGHT",[[4000,0],[4000,5000]],"right"),
                    ],
                },
                {
                    "storey_id":"FF","name":"First floor","elevation_mm":3000,"height_mm":3000,
                    "walls":[
                        _wall("FF-FRONT",[[0,0],[4000,0]],"front",[
                            {"id":"W3","kind":"window","offset_mm":1200,"width_mm":1500,"height_mm":1200,"sill_mm":900}
                        ]),
                        _wall("FF-REAR",[[0,5000],[4000,5000]],"rear"),
                        _wall("FF-LEFT",[[0,0],[0,5000]],"left"),
                        _wall("FF-RIGHT",[[4000,0],[4000,5000]],"right"),
                    ],
                },
            ],
        },
    }


def test_four_facades_are_generated_with_floor_levels_and_opening_positions():
    result=generate_four_facade_elevations(_project())
    facades=result["facades"]
    assert set(facades)=={"front","rear","left","right"}
    assert all(item["status"]=="elevation_generated" for item in facades.values())
    assert facades["front"]["wall_count"]==2
    assert facades["front"]["opening_count"]==3
    assert facades["left"]["opening_count"]==1
    front_window=next(
        opening
        for wall in facades["front"]["walls"]
        for opening in wall["openings"]
        if opening["opening_id"]=="W3"
    )
    assert front_window["z_bottom_mm"]==pytest.approx(3900)
    assert front_window["z_top_mm"]==pytest.approx(5100)
    assert "FRONT ELEVATION" in facades["front"]["svg"]


def test_reversed_wall_direction_preserves_opening_offset_from_local_start():
    project=_project()
    front=project["building"]["storeys"][0]["walls"][0]
    front["points_mm"]=[[4000,0],[0,0]]
    result=generate_four_facade_elevations(project)
    door=next(
        opening
        for wall in result["facades"]["front"]["walls"]
        for opening in wall["openings"]
        if opening["opening_id"]=="D1"
    )
    assert door["x_start_mm"]==pytest.approx(2100)
    assert door["x_end_mm"]==pytest.approx(3000)


def test_unconfirmed_storey_count_cannot_generate_facades():
    project=_project()
    project["building"]["storey_confirmation"]="unknown"
    with pytest.raises(ArchitecturalElevationError,match="Storey count must be confirmed"):
        generate_four_facade_elevations(project)


def test_missing_facade_is_reported_without_mirroring_or_inventing_geometry():
    project=_project()
    project["building"]["storeys"][0]["walls"]=[
        wall for wall in project["building"]["storeys"][0]["walls"]
        if wall["facade"]!="right"
    ]
    project["building"]["storeys"][1]["walls"]=[
        wall for wall in project["building"]["storeys"][1]["walls"]
        if wall["facade"]!="right"
    ]
    result=generate_four_facade_elevations(project)
    assert result["facades"]["right"]["status"]=="facade_unavailable_no_confirmed_aligned_walls"
    assert result["facades"]["right"]["svg"]==""


def test_non_axis_aligned_exterior_wall_is_not_forced_into_wrong_facade():
    project=_project()
    wall=project["building"]["storeys"][0]["walls"][0]
    wall["points_mm"]=[[0,0],[4000,100]]
    result=generate_four_facade_elevations(project,alignment_tolerance_mm=5)
    assert result["facades"]["front"]["wall_count"]==1
    assert result["facades"]["front"]["skipped_wall_candidates"][0]["status"]=="not_aligned_to_orthogonal_facade_axis"


def test_opening_outside_host_wall_is_rejected():
    project=_project()
    project["building"]["storeys"][0]["walls"][0]["openings"][0]["offset_mm"]=3800
    with pytest.raises(ArchitecturalElevationError,match="exceeds host wall"):
        generate_four_facade_elevations(project)
