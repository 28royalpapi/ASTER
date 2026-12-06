# FloorPlanCAD source audit — 2026-12-06

## Decision

Do not place FloorPlanCAD in ASTER's production/commercial training corpus yet. Keep it registered as a high-value external research/benchmark source, quarantined from training until written commercial-training permission is obtained from the relevant rights holders.

This is a rights decision, not a judgement on technical quality. The dataset is technically valuable for architectural drawing understanding.

## What was verified

### Original FloorPlanCAD release
- Official project page: https://floorplancad.github.io/
- Paper: Fan et al., FloorPlanCAD: A Large-Scale CAD Drawing Dataset for Panoptic Symbol Spotting, ICCV 2021.
- The updated release advertises 15,663 real CAD floor-plan drawings.
- Native drawing representation: SVG, with corresponding PNG raster and COCO visualizations.
- 30 semantic classes: 28 object classes (doors, windows, furniture, appliances, equipment) and 2 region classes (wall, parking).
- Public card describes 100+ architectural projects including residential towers, schools, hospitals, shopping malls and offices.
- Drawings are cropped into 20 m × 20 m blocks, with sensitive text removed and about 50% retention. These are not necessarily complete project floor plans and are not a reliable bungalow/storey classification source.
- Official site links three Google Drive archives: train-00.tar.xz, train-01.tar.xz, and test-00.tar.xz.

### Rights and licence gate
The official project page states that annotations and website are CC BY-NC 4.0, and that the authors do not own the copyright of the drawings. Downloaders accept responsibility for use of copies of copyrighted drawings.

Therefore, the CC BY-NC annotation licence is not a commercial licence for the underlying architectural drawings. ASTER is intended to become a commercial engineering product. Do not copy these drawings into ASTER's production training set or fine-tune a commercial model on them until written permission covering the drawings and commercial AI training is obtained from the relevant rights holders.

A Hugging Face mirror displays a CC BY-SA 4.0 repository badge, but its own README repeats the original CC BY-NC annotation notice and says the source drawings are not owned by the dataset authors. The mirror badge is not sufficient evidence that the underlying drawings can be commercially used. Treat the source-level restriction as controlling.

## Hugging Face mirrors inspected

### Voxel51/FloorPlanCAD
- Public dataset repository: https://huggingface.co/datasets/Voxel51/FloorPlanCAD
- Verified 5,308 PNG files, approximately 454,168,143 bytes across the repository.
- The repository contains PNG images and metadata/readme files; no SVG originals or standalone annotation files were present in the inspected file tree.
- Dataset card identifies this as a test split with 5,308 samples.
- Useful image-only architectural symbol-recognition/segmentation benchmark, not the complete 15,663-vector-drawing release.

### moinmiami/FloorPlanCAD
- Mirror of the same Voxel51 content. File listing and folder object ID match the Voxel51 mirror.
- Do not count it as an additional 5,308 drawings. It is a duplicate mirror.

### saiashish29/FloorPlanCAD
- Public repository: https://huggingface.co/datasets/saiashish29/FloorPlanCAD
- Derived graph-learning dataset (about 986 MB of graph shards, plus models and other files), not the original SVG/PNG drawing corpus.
- Marked CC BY-NC 4.0 and derived from FloorPlanCAD.
- Useful as a research reference for vector-primitive graph modelling; not a substitute for original drawing sheets and not an additional set of independent source drawings.

## ASTER integration status

| Item | Status |
|---|---|
| Official source identified | Verified |
| Original archive links identified | Verified |
| Hugging Face image mirror inspected | Verified |
| Duplicate mirror detected | Verified |
| Original SVG archives downloaded into ASTER | No |
| FloorPlanCAD images copied into ASTER/Hugging Face | No |
| Added to accepted production training count | 0 |
| Commercial training rights cleared | No |

The current Hugging Face connection authenticates as Justin75685 with read-repos but no write-repos scope. It can inspect public repositories but cannot upload a new dataset to the user's Hugging Face account through the current credential.

## Required next action
1. Obtain written permission from the dataset authors and/or original drawing providers for commercial AI training and derived model weights.
2. If permission is granted, acquire the official three archives and retain SVG vector geometry, layers, annotations, original IDs and source provenance.
3. Build a parser to preserve SVG primitives/layers and map the 30 labels into ASTER's canonical drawing ontology.
4. Keep crop-level granularity explicit. Do not label crops as complete bungalow, one-storey or multi-storey project sheets unless independently supported.
5. Add accepted samples to ASTER only after rights review, file validation, duplicate detection and human spot checks.

## Source links
- Official dataset and licence: https://floorplancad.github.io/
- ICCV paper: https://openaccess.thecvf.com/content/ICCV2021/html/Fan_FloorPlanCAD_A_Large-Scale_CAD_Drawing_Dataset_for_Panoptic_Symbol_ICCV_2021_paper.html
- Voxel51 Hugging Face mirror: https://huggingface.co/datasets/Voxel51/FloorPlanCAD
- Derived graph dataset: https://huggingface.co/datasets/saiashish29/FloorPlanCAD

## Synthetic corpus disposition
The 120-project synthetic teaching corpus was rejected after visual inspection because its sheets were repetitive and schematic. It is to be removed from the active corpus, curriculum index, generator and README. It is not counted as ASTER training data. The original real drawing collection must remain unchanged.
The 120-project synthetic teaching corpus was rejected after visual inspection. It has been removed from the active corpus, curriculum index, generator and README. It is not counted as ASTER training data. The original real drawing collection is unchanged.
