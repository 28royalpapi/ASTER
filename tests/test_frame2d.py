import json
import math
from pathlib import Path

import pytest

from aster_core.frame2d import FrameAnalysisError, analyze_frame2d, load_frame_model


ROOT=Path(__file__).resolve().parents[1]
SAMPLE=ROOT/"examples"/"frame2d_cantilever.json"


def _model(raw):
    return load_frame_model(raw)


def test_cantilever_uniform_load_matches_closed_form_reaction_deflection_and_moment():
    raw=json.loads(SAMPLE.read_text(encoding="utf-8"))
    model=_model(raw)
    report=analyze_frame2d(model)
    case=report["load_cases"][0]
    reaction=case["support_reactions"]["N1"]
    disp=case["displacements"]["N2"]

    length=3000.0
    e=200000.0
    inertia=800000000.0
    q=10.0
    expected_vertical=q*length
    expected_moment=q*length**2/2
    expected_tip_deflection=-(q*length**4)/(8*e*inertia)
    expected_tip_rotation=-(q*length**3)/(6*e*inertia)

    assert reaction["fy_n"]==pytest.approx(expected_vertical,rel=1e-9)
    assert reaction["mz_n_mm"]==pytest.approx(expected_moment,rel=1e-9)
    assert disp["uy_mm"]==pytest.approx(expected_tip_deflection,rel=1e-9)
    assert disp["rz_rad"]==pytest.approx(expected_tip_rotation,rel=1e-9)
    assert case["equilibrium_check"]["status"]=="pass"


def test_simply_supported_two_element_beam_matches_closed_form_midspan_deflection():
    raw={
        "schema_version":"1.0.0","model_id":"SSB","project_id":"P",
        "units":{"length":"mm","force":"N","moment":"N*mm","stress":"N/mm2","area":"mm2","inertia":"mm4","distributed_load":"N/mm"},
        "load_cases":[{"load_case_id":"G","name":"Uniform gravity load"}],
        "nodes":[
            {"node_id":"A","x_mm":0,"y_mm":0,"restraints":{"ux":True,"uy":True,"rz":False},"loads":{}},
            {"node_id":"M","x_mm":1500,"y_mm":0,"restraints":{"ux":False,"uy":False,"rz":False},"loads":{}},
            {"node_id":"B","x_mm":3000,"y_mm":0,"restraints":{"ux":False,"uy":True,"rz":False},"loads":{}},
        ],
        "members":[
            {"member_id":"AB1","start_node":"A","end_node":"M","elastic_modulus_n_per_mm2":200000,"area_mm2":10000,"inertia_mm4":800000000,"loads":[{"load_case_id":"G","qy_n_per_mm":-10}]},
            {"member_id":"AB2","start_node":"M","end_node":"B","elastic_modulus_n_per_mm2":200000,"area_mm2":10000,"inertia_mm4":800000000,"loads":[{"load_case_id":"G","qy_n_per_mm":-10}]},
        ],
    }
    report=analyze_frame2d(_model(raw))
    case=report["load_cases"][0]
    assert case["support_reactions"]["A"]["fy_n"]==pytest.approx(15000,rel=1e-9)
    assert case["support_reactions"]["B"]["fy_n"]==pytest.approx(15000,rel=1e-9)
    expected=-(5*10*3000**4)/(384*200000*800000000)
    assert case["displacements"]["M"]["uy_mm"]==pytest.approx(expected,rel=1e-8)


def test_axial_bar_response_matches_pl_n_over_ea():
    raw={
        "schema_version":"1.0.0","model_id":"AXIAL","project_id":"P",
        "units":{"length":"mm","force":"N","moment":"N*mm","stress":"N/mm2","area":"mm2","inertia":"mm4","distributed_load":"N/mm"},
        "load_cases":[{"load_case_id":"N","name":"Axial tension"}],
        "nodes":[
            {"node_id":"A","x_mm":0,"y_mm":0,"restraints":{"ux":True,"uy":True,"rz":True},"loads":{}},
            {"node_id":"B","x_mm":3000,"y_mm":0,"restraints":{"ux":False,"uy":True,"rz":True},"loads":{"N":{"fx_n":10000}}},
        ],
        "members":[{"member_id":"T1","start_node":"A","end_node":"B","elastic_modulus_n_per_mm2":200000,"area_mm2":10000,"inertia_mm4":800000000,"loads":[]}],
    }
    case=analyze_frame2d(_model(raw))["load_cases"][0]
    assert case["displacements"]["B"]["ux_mm"]==pytest.approx(10000*3000/(200000*10000),rel=1e-9)
    assert case["support_reactions"]["A"]["fx_n"]==pytest.approx(-10000,rel=1e-9)


def test_linear_load_combination_is_superposed_from_named_load_cases():
    raw=json.loads(SAMPLE.read_text(encoding="utf-8"))
    raw["load_cases"].append({"load_case_id":"LC2","name":"Second load"})
    raw["members"][0]["loads"].append({"load_case_id":"LC2","qy_n_per_mm":-5})
    raw["load_combinations"]=[{"combination_id":"C1","name":"1.0 LC1 + 2.0 LC2","factors":{"LC1":1.0,"LC2":2.0}}]
    report=analyze_frame2d(_model(raw))
    combo=report["load_combinations"][0]
    assert combo["support_reactions"]["N1"]["fy_n"]==pytest.approx(60000,rel=1e-9)
    assert combo["displacements"]["N2"]["uy_mm"]==pytest.approx(-3*10*3000**4/(8*200000*800000000),rel=1e-9)


def test_unrestrained_mechanism_is_rejected():
    raw=json.loads(SAMPLE.read_text(encoding="utf-8"))
    raw["nodes"][0]["restraints"]={"ux":False,"uy":False,"rz":False}
    with pytest.raises(FrameAnalysisError,match="restrained support"):
        analyze_frame2d(_model(raw))


def test_singular_frame_dof_is_reported_as_mechanism():
    raw=json.loads(SAMPLE.read_text(encoding="utf-8"))
    raw["nodes"][0]["restraints"]={"ux":True,"uy":True,"rz":False}
    raw["nodes"][1]["restraints"]={"ux":False,"uy":False,"rz":False}
    with pytest.raises(FrameAnalysisError,match="singular or unstable"):
        analyze_frame2d(_model(raw))


def test_wrong_units_and_zero_length_members_are_rejected():
    raw=json.loads(SAMPLE.read_text(encoding="utf-8"))
    raw["units"]["length"]="m"
    with pytest.raises(FrameAnalysisError,match="units"):
        load_frame_model(raw)
    raw=json.loads(SAMPLE.read_text(encoding="utf-8"))
    raw["nodes"][1]["x_mm"]=0
    with pytest.raises(FrameAnalysisError,match="length is zero"):
        analyze_frame2d(_model(raw))


def test_node_loads_and_member_distributed_loads_use_declared_load_cases():
    raw=json.loads(SAMPLE.read_text(encoding="utf-8"))
    raw["nodes"][1]["loads"]={"UNKNOWN":{"fy_n":-100}}
    with pytest.raises(FrameAnalysisError,match="unknown load case"):
        load_frame_model(raw)



def test_vertical_column_under_horizontal_top_load_uses_correct_local_global_axes():
    raw={
        "schema_version":"1.0.0","model_id":"COLUMN-CANTILEVER","project_id":"P",
        "units":{"length":"mm","force":"N","moment":"N*mm","stress":"N/mm2","area":"mm2","inertia":"mm4","distributed_load":"N/mm"},
        "load_cases":[{"load_case_id":"W","name":"Horizontal lateral load"}],
        "nodes":[
            {"node_id":"BASE","x_mm":0,"y_mm":0,"restraints":{"ux":True,"uy":True,"rz":True},"loads":{}},
            {"node_id":"TOP","x_mm":0,"y_mm":3000,"restraints":{"ux":False,"uy":False,"rz":False},"loads":{"W":{"fx_n":10000}}},
        ],
        "members":[{"member_id":"COL-1","start_node":"BASE","end_node":"TOP","elastic_modulus_n_per_mm2":200000,"area_mm2":10000,"inertia_mm4":800000000,"loads":[]}],
    }
    case=analyze_frame2d(_model(raw))["load_cases"][0]
    expected=10000*3000**3/(3*200000*800000000)
    assert case["displacements"]["TOP"]["ux_mm"]==pytest.approx(expected,rel=1e-9)
    assert case["support_reactions"]["BASE"]["fx_n"]==pytest.approx(-10000,rel=1e-9)
    assert case["equilibrium_check"]["status"]=="pass"



def test_frame_calculation_trace_reports_actual_stiffness_substitutions():
    raw=json.loads(SAMPLE.read_text(encoding="utf-8"))
    case=analyze_frame2d(_model(raw))["load_cases"][0]
    trace=case["calculation_trace"]["member_calculations"][0]
    assert trace["stiffness_term_substitutions"]["EA_over_L_n_per_mm"]==pytest.approx(200000*10000/3000)
    assert trace["stiffness_term_substitutions"]["12EI_over_L3_n_per_mm"]==pytest.approx(12*200000*800000000/3000**3)
    assert trace["stiffness_term_substitutions"]["6EI_over_L2_n"]==pytest.approx(6*200000*800000000/3000**2)



def test_cantilever_member_diagram_matches_closed_form_shear_and_moment_distribution():
    raw=json.loads(SAMPLE.read_text(encoding="utf-8"))
    case=analyze_frame2d(_model(raw))["load_cases"][0]
    diagram=case["member_action_diagrams"]["B1"]
    start=diagram["stations"][0]
    tip=diagram["stations"][-1]
    assert start["V_local_n"]==pytest.approx(-30000,rel=1e-9)
    assert start["M_local_n_mm"]==pytest.approx(-45000000,rel=1e-9)
    assert tip["V_local_n"]==pytest.approx(0,abs=1e-6)
    assert tip["M_local_n_mm"]==pytest.approx(0,abs=1e-4)
    assert diagram["envelopes"]["M_min_n_mm"]==pytest.approx(-45000000,rel=1e-9)


def test_simply_supported_beam_moment_diagram_matches_q_l_squared_over_eight():
    raw={
        "schema_version":"1.0.0","model_id":"SSB-DIAGRAM","project_id":"P",
        "units":{"length":"mm","force":"N","moment":"N*mm","stress":"N/mm2","area":"mm2","inertia":"mm4","distributed_load":"N/mm"},
        "load_cases":[{"load_case_id":"G","name":"Uniform gravity"}],
        "nodes":[
            {"node_id":"A","x_mm":0,"y_mm":0,"restraints":{"ux":True,"uy":True,"rz":False},"loads":{}},
            {"node_id":"B","x_mm":3000,"y_mm":0,"restraints":{"ux":False,"uy":True,"rz":False},"loads":{}},
        ],
        "members":[{"member_id":"AB","start_node":"A","end_node":"B","elastic_modulus_n_per_mm2":200000,"area_mm2":10000,"inertia_mm4":800000000,"loads":[{"load_case_id":"G","qy_n_per_mm":-10}]}],
    }
    case=analyze_frame2d(_model(raw))["load_cases"][0]
    diagram=case["member_action_diagrams"]["AB"]
    mid=diagram["stations"][10]
    expected=10*3000**2/8
    assert mid["x_from_start_mm"]==pytest.approx(1500)
    assert mid["M_local_n_mm"]==pytest.approx(expected,rel=1e-9)
    assert diagram["envelopes"]["M_max_n_mm"]==pytest.approx(expected,rel=1e-9)


def test_combination_reports_rebuild_member_action_diagrams():
    raw=json.loads(SAMPLE.read_text(encoding="utf-8"))
    report=analyze_frame2d(_model(raw))
    combination=report["load_combinations"][0]
    diagram=combination["member_action_diagrams"]["B1"]
    assert diagram["envelopes"]["M_min_n_mm"]==pytest.approx(-67500000,rel=1e-9)
    assert diagram["stations"][-1]["M_local_n_mm"]==pytest.approx(0,abs=1e-4)



def test_member_diagram_adds_exact_moment_stationary_point_between_regular_samples():
    from aster_core.frame2d import _member_action_diagrams

    raw=json.loads(SAMPLE.read_text(encoding="utf-8"))
    model=_model(raw)
    diagram=_member_action_diagrams(model,{
        "B1":{
            "start":{"n_axial_n":0.0,"v_local_n":15000.0,"m_local_n_mm":0.0},
            "end":{"n_axial_n":0.0,"v_local_n":0.0,"m_local_n_mm":0.0},
        }
    },{"LC1":1.0})["B1"]
    critical=[x for x in diagram["stations"] if x["station_reason"]=="moment_stationary_point"]
    assert len(critical)==1
    assert critical[0]["x_from_start_mm"]==pytest.approx(1500)
