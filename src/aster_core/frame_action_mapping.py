"""Map 3D frame member-end actions into explicitly oriented column design axes.

The adapter never guesses section orientation or axial compression sign. Each
column-segment binding must provide its two global design axes and a reviewed
compression sign convention. Returned actions are suitable as a source record
for ASTER's building-level column orchestrator; they are not themselves a
column design or code check.
"""
from __future__ import annotations

from math import sqrt
from typing import Any, Mapping


class FrameActionMappingError(ValueError):
    """Frame member actions cannot safely be mapped into a column design model."""


def _vector(raw: Any, label: str) -> tuple[float, float, float]:
    if not isinstance(raw, (list, tuple)) or len(raw) != 3:
        raise FrameActionMappingError(f"{label} must contain three global components")
    values = tuple(float(v) for v in raw)
    if not all(abs(v) < float("inf") for v in values):
        raise FrameActionMappingError(f"{label} contains non-finite values")
    return values


def _dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def _norm(v):
    return sqrt(_dot(v, v))


def _unit(v, label):
    length = _norm(v)
    if length <= 1e-10:
        raise FrameActionMappingError(f"{label} must not be a zero vector")
    return tuple(x/length for x in v)


def _global_from_local(local_axes_global, local_x, local_y, local_z):
    # local_axes_global stores unit local x/y/z axes as row vectors in global coordinates.
    return tuple(
        local_x*local_axes_global[0][i]
        + local_y*local_axes_global[1][i]
        + local_z*local_axes_global[2][i]
        for i in range(3)
    )


def map_space_frame_actions_to_column_segments(
    *,
    space_frame_result: Mapping[str, Any],
    bindings: list[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Convert selected frame member-end actions into column segment action rows.

    Binding fields:
      segment_id, combination_id, frame_element_id, member_end ('i'|'j'),
      design_axis_x_global, design_axis_y_global, axial_compression_sign,
      source_reference, verification_status, reviewer_role, reviewer_registration.

    For a reviewed structural model, provenance must be 'verified'. For an
    illustrative fixture, mark every binding 'illustrative_fixture_not_for_design'.
    """
    if space_frame_result.get("schema_id") != "aster_space_frame_result_v1":
        raise FrameActionMappingError("Unsupported space-frame result schema")
    if not isinstance(bindings, list) or not bindings:
        raise FrameActionMappingError("At least one column action binding is required")

    model_status = space_frame_result.get("model_status")
    if model_status not in {"reviewed_structural_model", "illustrative_fixture_not_for_design"}:
        raise FrameActionMappingError("Space-frame result must declare reviewed or illustrative model status")
    analysis_model_id = str(space_frame_result.get("analysis_model_id", "")).strip()
    if not analysis_model_id:
        raise FrameActionMappingError("Space-frame result is missing analysis_model_id")

    combinations = {}
    for combo in space_frame_result.get("results_by_combination", []):
        combo_id = str(combo.get("combination_id", ""))
        if not combo_id or combo_id in combinations:
            raise FrameActionMappingError("Space-frame result has missing or duplicate combination IDs")
        members = {}
        for member in combo.get("member_end_actions", []):
            element_id = str(member.get("element_id", ""))
            if not element_id or element_id in members:
                raise FrameActionMappingError(f"Combination {combo_id} has missing or duplicate member IDs")
            members[element_id] = member
        combinations[combo_id] = members

    required_status = (
        "verified" if model_status == "reviewed_structural_model"
        else "illustrative_fixture_not_for_design"
    )
    output = []
    seen = set()
    for binding in bindings:
        if not isinstance(binding, Mapping):
            raise FrameActionMappingError("Each frame-action binding must be an object")
        segment_id = str(binding.get("segment_id", "")).strip()
        combo_id = str(binding.get("combination_id", "")).strip()
        element_id = str(binding.get("frame_element_id", "")).strip()
        end = str(binding.get("member_end", "")).strip().lower()
        if not segment_id or not combo_id or not element_id or end not in {"i", "j"}:
            raise FrameActionMappingError("Binding requires segment_id, combination_id, frame_element_id and member_end i/j")
        key = (segment_id, combo_id)
        if key in seen:
            raise FrameActionMappingError(f"Duplicate column action binding for {segment_id}/{combo_id}")
        seen.add(key)
        if combo_id not in combinations or element_id not in combinations[combo_id]:
            raise FrameActionMappingError(
                f"Frame result has no member {element_id} in combination {combo_id}"
            )

        axes = combinations[combo_id][element_id].get("local_axes_global")
        if not isinstance(axes, list) or len(axes) != 3:
            raise FrameActionMappingError(f"{element_id} has no three-axis local orientation")
        local_axes = tuple(_unit(_vector(axis, f"{element_id} local axis"), f"{element_id} local axis") for axis in axes)
        for i in range(3):
            for j in range(i+1, 3):
                if abs(_dot(local_axes[i], local_axes[j])) > 1e-6:
                    raise FrameActionMappingError(f"{element_id} local axes are not orthogonal")

        axis_x = _unit(_vector(binding.get("design_axis_x_global"), f"{segment_id} design_axis_x_global"), "design axis x")
        axis_y = _unit(_vector(binding.get("design_axis_y_global"), f"{segment_id} design_axis_y_global"), "design axis y")
        if abs(_dot(axis_x, axis_y)) > 1e-6:
            raise FrameActionMappingError(f"{segment_id} design axes are not orthogonal")
        if abs(_dot(axis_x, local_axes[0])) > 1e-5 or abs(_dot(axis_y, local_axes[0])) > 1e-5:
            raise FrameActionMappingError(
                f"{segment_id} design axes must be perpendicular to the member longitudinal axis"
            )

        compression_sign = binding.get("axial_compression_sign")
        if compression_sign not in (-1, 1):
            raise FrameActionMappingError(
                f"{segment_id} requires explicit axial_compression_sign of +1 or -1"
            )
        if binding.get("verification_status") != required_status:
            raise FrameActionMappingError(
                f"{segment_id} binding verification_status must be {required_status!r}"
            )
        source_reference = str(binding.get("source_reference", "")).strip()
        if not source_reference:
            raise FrameActionMappingError(f"{segment_id} binding requires source_reference")
        reviewer_role = str(binding.get("reviewer_role", "")).strip()
        reviewer_registration = str(binding.get("reviewer_registration", "")).strip()
        if model_status == "reviewed_structural_model" and (not reviewer_role or not reviewer_registration):
            raise FrameActionMappingError(
                f"{segment_id} reviewed binding requires reviewer_role and reviewer_registration"
            )

        member = combinations[combo_id][element_id]
        field = "local_end_actions_i" if end == "i" else "local_end_actions_j"
        end_actions = member.get(field)
        if not isinstance(end_actions, Mapping):
            raise FrameActionMappingError(f"{element_id} is missing {field}")

        axial = float(end_actions["axial_kN"])*compression_sign
        if axial < -1e-8:
            raise FrameActionMappingError(
                f"{segment_id}/{combo_id} is in axial tension; the current RC column solver is limited to compression"
            )
        moment_global = _global_from_local(
            local_axes,
            float(end_actions["torsion_kNm"]),
            float(end_actions["moment_y_kNm"]),
            float(end_actions["moment_z_kNm"]),
        )
        shear_global = _global_from_local(
            local_axes,
            0.0,
            float(end_actions["shear_y_kN"]),
            float(end_actions["shear_z_kN"]),
        )
        mx = abs(_dot(moment_global, axis_x))
        my = abs(_dot(moment_global, axis_y))
        vx = abs(_dot(shear_global, axis_x))
        vy = abs(_dot(shear_global, axis_y))

        output.append({
            "segment_id": segment_id,
            "combination_id": combo_id,
            "axial_compression_kN": max(0.0, axial),
            "signed_moment_x_kNm": _dot(moment_global, axis_x),
            "signed_moment_y_kNm": _dot(moment_global, axis_y),
            "moment_x_kNm": mx,
            "moment_y_kNm": my,
            "shear_x_kN": vx,
            "shear_y_kN": vy,
            "loading_classification": (
                "biaxial_bending_about_both_principal_axes" if mx > 1e-8 and my > 1e-8
                else "uniaxial_bending_about_one_principal_axis" if mx > 1e-8 or my > 1e-8
                else "axial_action_no_applied_frame_moment_recorded"
            ),
            "analysis_model_id": analysis_model_id,
            "frame_element_id": element_id,
            "member_end": end,
            "source_reference": source_reference,
            "frame_member_source_reference": member.get("source_reference"),
            "verification_status": required_status,
            "reviewer_role": reviewer_role or "illustrative_fixture_author",
            "reviewer_registration": reviewer_registration or "NOT_A_REAL_REGISTRATION",
        })
    return output


def map_space_frame_column_end_pairs(
    *,
    space_frame_result: Mapping[str, Any],
    bindings: list[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Map both column ends and preserve signed M1/M2 envelopes per design axis.

    Each binding uses the fields documented by map_space_frame_actions_to_column_segments,
    except member_end is supplied internally for both i and j ends. It must
    additionally supply end_moment_sign_x and end_moment_sign_y (+1 or -1),
    which resolve the project's sign convention for the mapped column axes.

    The smaller absolute end moment is returned as signed M1; the larger
    absolute end moment is returned as positive M2, matching the signed-end-
    moment input convention used by the current BS 8110 braced-slender check.
    """
    if not isinstance(bindings, list) or not bindings:
        raise FrameActionMappingError("At least one paired column binding is required")
    output = []
    seen = set()
    for binding in bindings:
        if not isinstance(binding, Mapping):
            raise FrameActionMappingError("Each paired binding must be an object")
        segment_id = str(binding.get("segment_id", "")).strip()
        combo_id = str(binding.get("combination_id", "")).strip()
        key = (segment_id, combo_id)
        if not segment_id or not combo_id or key in seen:
            raise FrameActionMappingError("Paired bindings require unique segment_id/combination_id")
        seen.add(key)
        sign_x = binding.get("end_moment_sign_x")
        sign_y = binding.get("end_moment_sign_y")
        if sign_x not in (-1, 1) or sign_y not in (-1, 1):
            raise FrameActionMappingError(
                f"{segment_id} requires explicit end_moment_sign_x and end_moment_sign_y of +1 or -1"
            )
        left_binding = dict(binding)
        right_binding = dict(binding)
        left_binding["member_end"] = "i"
        right_binding["member_end"] = "j"
        left = map_space_frame_actions_to_column_segments(
            space_frame_result=space_frame_result, bindings=[left_binding]
        )[0]
        right = map_space_frame_actions_to_column_segments(
            space_frame_result=space_frame_result, bindings=[right_binding]
        )[0]

        def ordered_pair(a: float, b: float, sign: int) -> tuple[float, float]:
            a *= sign
            b *= sign
            if abs(a) <= abs(b):
                return a, abs(b)
            return b, abs(a)

        m1x, m2x = ordered_pair(
            left["signed_moment_x_kNm"], right["signed_moment_x_kNm"], sign_x
        )
        m1y, m2y = ordered_pair(
            left["signed_moment_y_kNm"], right["signed_moment_y_kNm"], sign_y
        )
        mx = max(abs(m1x), m2x)
        my = max(abs(m1y), m2y)
        output.append({
            **left,
            "member_end": "both",
            "axial_compression_kN": max(
                left["axial_compression_kN"], right["axial_compression_kN"]
            ),
            "moment_x_kNm": mx,
            "moment_y_kNm": my,
            "end_moment_1_x_kNm": m1x,
            "end_moment_2_x_kNm": m2x,
            "end_moment_1_y_kNm": m1y,
            "end_moment_2_y_kNm": m2y,
            "shear_x_kN": max(left["shear_x_kN"], right["shear_x_kN"]),
            "shear_y_kN": max(left["shear_y_kN"], right["shear_y_kN"]),
            "loading_classification": (
                "biaxial_bending_about_both_principal_axes" if mx > 1e-8 and my > 1e-8
                else "uniaxial_bending_about_one_principal_axis" if mx > 1e-8 or my > 1e-8
                else "axial_action_no_applied_frame_moment_recorded"
            ),
            "member_end_action_sources": {
                "i": left["frame_member_source_reference"],
                "j": right["frame_member_source_reference"],
            },
            "end_moment_sign_conventions": {
                "design_axis_x_sign": sign_x,
                "design_axis_y_sign": sign_y,
                "rule": "M1 is the smaller absolute end moment and remains signed; M2 is the larger absolute end moment and is positive"
            },
        })
    return output
