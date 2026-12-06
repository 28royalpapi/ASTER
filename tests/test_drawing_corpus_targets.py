import json
from pathlib import Path


ROOT = Path(__file__).parents[1]
PLAN = json.loads((ROOT / "data/drawings/corpus_targets_v1.json").read_text(encoding="utf-8"))


def test_three_drawing_corpus_targets_and_quota_sums_are_exact():
    targets = PLAN["targets"]
    assert targets["architectural"]["target_unique_real_sheets"] == 10_000
    assert targets["structural"]["target_unique_real_sheets"] == 10_000
    assert targets["paired_project_sets"]["target_verified_project_sets"] == 2_000
    assert sum(x["target"] for x in targets["architectural"]["distribution"]) == 10_000
    assert sum(x["target"] for x in targets["structural"]["distribution"]) == 10_000
    assert sum(x["target"] for x in targets["paired_project_sets"]["distribution"]) == 2_000


def test_pairs_are_project_level_subsets_not_extra_sheet_counts():
    policy = PLAN["counting_policy"]
    assert policy["paired_project_sets_are_subsets_of_architectural_and_structural_sheet_targets"]
    assert policy["one_physical_sheet_counts_once"]
    assert policy["PDF_and_PNG_of_same_sheet_count_as_one"]
    assert policy["synthetic_examples_count_towards_targets"] is False


def test_acquisition_progress_does_not_claim_discovered_or_declared_sources_as_ingested():
    progress = PLAN["progress"]
    assert progress["architectural_verified_ingested"] == 0
    assert progress["structural_verified_ingested"] == 0
    assert progress["paired_project_sets_verified_ingested"] == 0
    assert progress["declared_or_discovered_sources_are_not_ingested_counts"] is True


def test_large_collection_batches_have_explicit_crash_safety_limits():
    batch = PLAN["crash_resistant_acquisition"]
    assert batch["maximum_source_documents_per_batch"] <= 20
    assert batch["maximum_pages_per_batch"] <= 250
    assert batch["checkpoint_after_each_completed_source_file"]
    assert batch["resume_from_last_successful_checksum"]
    assert batch["never_process_all_20000_sheets_in_one_job"]
