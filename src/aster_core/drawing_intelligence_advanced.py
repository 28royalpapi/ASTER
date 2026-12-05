"""Eight additional evidence-gated architectural/structural drawing topics.

All cases are original synthetic vector sheets. They teach drawing interpretation,
not code approval or design capacity. Unknown/contradictory evidence fails closed.
"""
from __future__ import annotations
import argparse, hashlib, json, random
from collections import Counter
from pathlib import Path
from typing import Any

FAMILIES=("concept_and_scope","complete_normal_case","parameter_variation","sensitivity_and_boundary_change","missing_input_and_abstention","wrong_unit_or_coordinate_system","contradictory_or_wrong_revision","independent_oracle_and_explanation")
TOPICS=(
("architectural-door-window-and-opening-schedules","Architectural door, window and opening schedules","architectural"),
("architectural-room-area-and-finish-schedules","Room names, areas, occupancy labels and finish-schedule coordination","architectural"),
("structural-load-bearing-wall-evidence-and-continuity","Load-bearing wall evidence, continuity and opening interruptions","integrated"),
("beam-column-joint-and-member-continuity-drawings","Beam-column joint geometry, member continuity and framing hierarchy","structural"),
("structural-support-symbols-releases-and-restraint-evidence","Support symbols, end releases and restraint evidence across structural drawings","structural"),
("slab-opening-edge-and-load-transfer-drawings","Slab panels, openings, edge conditions and load-transfer evidence","structural"),
("staircase-structural-plans-sections-and-reinforcement","Staircase structural plans, sections, landings and reinforcement callouts","structural"),
("roof-framing-facade-secondary-support-and-cladding","Roof framing, facade secondary supports and cladding load interfaces","integrated"),
)
def _svg(title:str, labels:list[str])->str:
    body="".join(f'<text x="30" y="{80+i*34}" font-size="18">{label}</text>' for i,label in enumerate(labels))
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 420"><title>{title}</title><rect x="1" y="1" width="898" height="418" fill="white" stroke="black"/><text x="30" y="40" font-size="22">{title}</text>{body}</svg>'
def generate(per_topic:int=10000,seed:int=20261204):
    if per_topic<8 or per_topic%8: raise ValueError("per_topic must be >=8 and divisible by eight")
    for ti,(tid,title,discipline) in enumerate(TOPICS):
        for i in range(per_topic):
            family=FAMILIES[i%8]; rng=random.Random(seed+ti*1000003+i*104729)
            missing=family=="missing_input_and_abstention"; conflict=family=="contradictory_or_wrong_revision"; units=family=="wrong_unit_or_coordinate_system"
            labels=[f"GRID A-{rng.randint(1,6)}","LEVEL +0.000 / +3.000","REVISION C01","DETAIL / SCHEDULE REFERENCES"]
            if tid=="architectural-door-window-and-opening-schedules":
                observed={"doors":[f"D-{n:02d}" for n in range(1,5)],"windows":[f"W-{n:02d}" for n in range(1,4)],"fire_rating":"not_stated","hardware":"not_stated"}
                task="Match door/window tags between plan, elevation and schedule; do not infer fire rating, hardware or compliance when absent."
                oracle="Every matched tag must exist in both plan and schedule; absent properties remain unknown."
            elif tid=="architectural-room-area-and-finish-schedules":
                observed={"room_tags":["R01","R02","R03","R04"],"areas_m2":[12.0,14.4,10.8,16.2],"finish_codes":["F01","F02","F01","NOT_STATED"]}
                task="Reconcile room tags, calculated polygon areas and finish schedule; distinguish geometric area from approved occupancy or use."
                oracle="Recompute polygon areas independently; schedule omissions and conflicting room labels block promotion."
            elif tid=="structural-load-bearing-wall-evidence-and-continuity":
                observed={"architectural_wall_candidates":["W-A","W-B"],"structural_role":"unknown_without_structural_GA_sections_and_load_path","opening_interruptions":["OP-01"]}
                task="Assess whether wall candidates are structural using structural plans, sections, details and continuity evidence; architecture alone is insufficient."
                oracle="No wall is load-bearing solely because it is thick, external or continuous on an architectural plan."
            elif tid=="beam-column-joint-and-member-continuity-drawings":
                observed={"beam_marks":["B1","B2"],"column_marks":["C1","C2"],"joint_detail":"J-01","joint_capacity":"not_calculated"}
                task="Trace beam and column marks through framing plans, elevations, sections and joint details; identify discontinuities and missing joint evidence."
                oracle="Member continuity requires matching grid, level, mark, revision and detail references; no joint resistance inferred."
            elif tid=="structural-support-symbols-releases-and-restraint-evidence":
                observed={"support_symbols":["fixed","pinned","roller","unknown"],"rotation_restraint":"only_when_explicitly_defined_by_model_or_detail","semi_rigid_stiffness":"not_available"}
                task="Interpret support and end-restraint symbols only against the drawing legend, analysis-model convention and connection detail; flag ambiguous symbols."
                oracle="A fixed idealisation restrains the relevant rotation; a pin releases it; ambiguous or semi-rigid behaviour requires explicit stiffness/evidence."
            elif tid=="slab-opening-edge-and-load-transfer-drawings":
                observed={"slab_panels":["S1","S2"],"openings":["O1"],"edge_beam":"B-EDGE","load_transfer":"requires framing_and_detail_confirmation"}
                task="Reconcile slab boundaries, openings, edge beams, trimming members and support lines across plans and sections."
                oracle="Opening edges and support continuity must geometrically reconcile; capacity and reinforcement adequacy are not inferred."
            elif tid=="staircase-structural-plans-sections-and-reinforcement":
                observed={"flights":2,"landings":1,"waist_thickness_mm":"not_stated","bar_callouts":["T1"],"support_condition":"requires_section_and_connection_detail"}
                task="Coordinate stair plan, section, landing support and reinforcement callouts; identify missing dimensions and restraint details."
                oracle="Rise/run and levels must reconcile across views; no waist thickness, support fixity or bar grade is invented."
            else:
                observed={"roof_members":["RF1","RF2"],"facade_feature":"FC1","secondary_support":"requires_structural_detail","cladding_actions":"not_provided"}
                task="Trace roof framing and facade secondary support to structural details; separate primary gravity frame from secondary support and cladding actions."
                oracle="A facade feature outside the primary frame still requires its own self-weight and applicable cladding/wind action design."
            status="hold_for_resolution" if missing or conflict or units else "drawing_evidence_interpreted_not_design_approved"
            if missing: labels=labels[:1]
            svg=_svg(title,labels)
            row={"schema":"aster.drawing.advanced.case.v1","case_id":f"DRX-{ti+1:02d}-{i+1:05d}","topic_id":tid,"topic_title":title,"discipline":discipline,"case_family":family,
              "project_family_id":f"DRX-P-{i%250:03d}","dataset_split":"train" if (i%250)%10<8 else "validation" if (i%250)%10==8 else "test",
              "drawing_package":{"revision":"P02" if conflict else "C01","units":"ambiguous_mm_in" if units else "mm","sheets":[{"sheet_id":"A-501" if discipline=="architectural" else "S-501","discipline":discipline,"view_type":"coordinated_plan_section_schedule","revision":"P02" if conflict else "C01","entities":observed,"svg":svg}],"missing_evidence":["required cross-view or schedule sheet absent"] if missing else [],"revision_conflict":conflict},
              "task":task,"expected_answer":{"status":status,"observations":observed,"code_compliance":"not_assessed","capacity":"not_calculated","human_review_required":True},
              "worked_solution":["Index the sheet, revision, view and source region.","Match marks and geometry across plans, sections, elevations, schedules and details.","Keep missing or conflicting facts unresolved; do not infer design capacity or code compliance."],
              "independent_oracle":oracle,"negative_variants":[{"mutation":"Infer structural function or capacity from architectural appearance alone","expected":"unknown / not_assessable; request structural evidence"}],
              "provenance":{"origin":"ASTER_original_synthetic_vector","real_project_drawing":False,"not_for_construction_use":True,"review_status":"pending_independent_drawing_oracle_and_qualified_domain_review"},
              "training_ready":False,"record_fingerprint":hashlib.sha256(f"{tid}|{seed}|{i}|{family}".encode()).hexdigest()}
            yield row
def write(path:str,per_topic:int,seed:int):
    counts=Counter()
    with Path(path).open("w",encoding="utf-8") as f:
        for r in generate(per_topic,seed):
            f.write(json.dumps(r,sort_keys=True,separators=(",",":"))+"\n"); counts[r["topic_id"]]+=1
    return {"record_count":sum(counts.values()),"topic_count":len(TOPICS),"per_topic_counts":dict(counts),"training_ready":False,"status":"synthetic_pending_independent_review"}
def audit(path:str,per_topic:int):
    counts=Counter(); families=Counter(); fingerprints=set(); errors=[]; splits=Counter()
    import xml.etree.ElementTree as ET
    for n,line in enumerate(Path(path).open(encoding="utf-8"),1):
        r=json.loads(line); counts[r["topic_id"]]+=1; families[r["case_family"]]+=1; splits[r["dataset_split"]]+=1
        fp=r["record_fingerprint"]
        if fp in fingerprints: errors.append(f"duplicate fingerprint line {n}")
        fingerprints.add(fp)
        if r["provenance"]["real_project_drawing"] or not r["provenance"]["not_for_construction_use"]: errors.append(f"provenance gate line {n}")
        for s in r["drawing_package"]["sheets"]:
            try: ET.fromstring(s["svg"])
            except ET.ParseError: errors.append(f"invalid SVG line {n}")
        if r["expected_answer"]["capacity"]!="not_calculated" or r["expected_answer"]["code_compliance"]!="not_assessed": errors.append(f"unsafe design claim line {n}")
    expected=len(TOPICS)*per_topic
    if len(counts)!=len(TOPICS) or any(counts[t[0]]!=per_topic for t in TOPICS): errors.append("topic quota mismatch")
    if sum(families.values())!=expected or any(families[x]!=expected//8 for x in FAMILIES): errors.append("case-family balance mismatch")
    return {"total_records":sum(counts.values()),"topic_count":len(TOPICS),"per_topic_counts":dict(counts),"case_family_counts":dict(families),"split_counts":dict(splits),"unique_fingerprints":len(fingerprints),"errors":errors,"training_ready":False,"status":"audit_passed_pending_independent_review" if not errors else "audit_failed"}
def main():
    p=argparse.ArgumentParser(); p.add_argument("--output",required=True); p.add_argument("--per-topic",type=int,default=10000); p.add_argument("--seed",type=int,default=20261205); p.add_argument("--audit-output",required=True); a=p.parse_args()
    summary=write(a.output,a.per_topic,a.seed); report=audit(a.output,a.per_topic); Path(a.audit_output).write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"generation":summary,"audit":report},indent=2)); return 0 if not report["errors"] else 2
if __name__=="__main__": raise SystemExit(main())
