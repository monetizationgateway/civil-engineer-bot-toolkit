# civil-engineer-bot-toolkit

Tools that let a Grok Bot act as a **civil / architectural assistant** in any country: turn a person's words into a schematic drawing set, read an existing drawing set, take off quantities, and run first-pass code sanity checks. It works in metric or imperial, against the codes that place has adopted (for example IRC/IBC, ASCE 7, ACI 318, NDS and AISC in the US; NBC and IS 456/800/875/1893/10262 in India; Eurocodes plus the National Annex in the UK/EU; NCC and AS 3600/1170 in Australia; NBC/CSA in Canada).

Built-in calculators today cover **US and Indian codes**. For other codes, work from the published code text, mark values that have not been verified, and have a licensed local professional review the result.

> **Not engineering.** Everything here is concept / schematic or a screening calculation. It is **not** a code review, **not** a structural design,
> **not** for construction, and **not** a substitute for a licensed architect or engineer who is responsible for the project. The locally adopted code and its amendments, zoning and the authority having jurisdiction govern. Every output is stamped accordingly.

Status words used below are literal: **TESTED** = covered by `tests/` (run `python tests/run_all.py`), with what it was compared against;
**UNTESTED** = written from documentation but never run in the real application.

## Quick start

```bash
git clone https://github.com/monetizationgateway/civil-engineer-bot-toolkit
cd civil-engineer-bot-toolkit
./install.sh --test                 # venv + core deps + tests          (add --optional for OCR/regional/interop, --libredwg for DWG output)
source .venv/bin/activate
python -m design_from_brief examples/briefs/ranch_3bd_1600.json -o out/ranch --dwg
python tools/drawing_set.py index some_set.pdf -o out/index
python tools/us_takeoff.py plan out/ranch/plan.json out/ranch/brief_resolved.json -o out/ranch/takeoff.csv
```

## What is in the box

| Folder / file | Purpose | Status |
|---|---|---|
| `design_from_brief/` | **Drawings from words.** A structured brief (building type, beds/baths, target sf, stories, rooms, lot + setbacks, style) -> rule-based layout -> dimensioned floor plan per level, front and side elevations, one building section, site plan, room schedule (DXF with AIA layers + ft-in dimensions, DWG, PDF, PNG); 3D massing as IFC4 + GLB + rendered PNG; IRC sanity check; revise by editing the brief | **TESTED** (3 briefs, see below) |
| `tools/drawing_set.py` | **Read a drawing set (PDF):** sheet index, title block (sheet no., title, discipline), scales, door/window/room schedules -> CSV, page-region crops for a vision model, measure-with-scale, OCR fallback (tested with US-style sheet numbers; useful anywhere) | **TESTED on synthetic sets only** |
| `tools/us_takeoff.py` | **US quantity takeoff:** concrete CY, rebar lb, lumber pieces + board-ft, drywall sheets, roofing squares, paint gallons; plus a schematic takeoff straight from a generated plan | arithmetic **TESTED by hand calc**; plan-based mode is an estimate |
| `tools/us_code_checks.py` | **US code helpers:** IRC room areas/heights/egress/stairs/hall/guards/light-vent, ASCE 7 wind qz + snow + load combinations, NDS joist/beam, AISC W-shape beam, ACI beam flexure + development length, footing size | **TESTED by hand calc** (11 checks); rows flagged `verify` were recalled, not re-read from a licensed code |
| `tools/dxf_export.py` | DXF writer (AIA layers, ft-in architectural dimensions), layer re-mapping, DXF -> DWG via LibreDWG | DXF **TESTED** (ezdxf read-back); DWG **TESTED** by LibreDWG round trip (entity counts equal); **UNTESTED in AutoCAD** |
| `tools/drawing_ocr.py` | OCR dimension strings off CAD-exported PDFs (raster / vector-stroke modes) | worked only partly on exploded stroke fonts (Tesseract reads them poorly); use crops + a vision model |
| `tools/autocad/ce_*.lsp/.scr/.bat` | AutoLISP layer quantities (`CEQTY`), renumbering (`CERENUM`), batch plot, `accoreconsole` batch | **UNTESTED in real AutoCAD** |
| `tools/revit/` | pyRevit wall quantities, Dynamo beam placement | **UNTESTED in Revit** |
| `tools/interop/` | IFC (`bim_ifc`), STAAD/ETABS/SAP2000 text files (`frame_formats`), GIS (`gis_io`), LandXML (`landxml_io`), mesh (`mesh_io`), MS Project / Primavera (`schedule_io`) | round trips **TESTED** with open libraries; **UNTESTED in the commercial apps** |
| `regional/india_is/`, `regional/dewats/` | **India codes** (IS 10262 mix design, IS 875 loads, bar bending / rebar schedule, usable anywhere) and optional **DEWATS**/septic sizing (BORDA method), used when the project needs them | IS 10262 matches Annex A example; DEWATS matches Sasse Tab. 23 within the tolerances listed below |

## design_from_brief

```
words  ->  brief.json  ->  layout (rules)  ->  sheets (DXF / DWG / PDF / PNG)  +  model (IFC / GLB / PNG)  +  IRC sanity check  +  room schedule
              ^                                                                                                    |
              +---------------------- edit the brief (e.g. master +2 ft) and regenerate  <------------------------+
```

**Brief** (JSON or YAML; keys in `design_from_brief/brief.py`): `building_type` (`single_family` | `multifamily`), `style`, `stories` (1-2),
`target_sqft`, `bedrooms`, `bathrooms` (2.5 = two full + powder), `garage {type, cars}`, `ceiling_height_ft`, `lot {width_ft, depth_ft, setbacks{front,rear,side}}`
(street on the south), `rooms {master: {min_w, min_sf}}`, `adjacencies [["kitchen","living","open"], ...]`, `units {count, bedrooms, bathrooms, sqft, per_floor}`.
Missing required items come back as questions (`resolve()` returns them) - the bot's skill asks the owner and fills the brief.

**Revise:** `python -m design_from_brief brief.json -o out/v2 --compare out/v1 --grow master:+2` (or `--set rooms.master.min_w=19 --set bedrooms=4`).
The run prints which rooms changed (e.g. primary bedroom 233 -> 261 sf, primary bath 76 -> 59 sf).

**Layout method (rules, no ML):** double-loaded banded plan: street-side row + hall band + rear row; public wing west, private wing east; room widths proportional to nominal
area with IRC-driven minimum widths; the footprint grows if the program needs it; attached garage west; U-stair stacked over U-stair; apartments are two mirrored units
around a stair core. Doors/windows by adjacency and exterior-wall rules (egress casement in every bedroom, glazing sized to >= 9 % of floor area).

**Outputs per run** (`-o DIR`): `dxf/*.dxf`, `dwg/*.dwg` (with `--dwg`), `set.pdf`, `png/*.png` (plans, `elevation_S`, `elevation_E`, `section_AA`, `site_plan`, `room_schedule`),
`room_schedule.csv/json`, `irc_check.md/json`, `model.ifc`, `model.glb`, `massing.png`, `plan.json`, `brief_resolved.json`, `summary.json`.

**Tested on three synthetic briefs** (`examples/briefs/`, outputs in `examples/sample_output/`):

| Brief | Result | IRC sanity rows |
|---|---|---|
| 3 bd / 2 ba ranch, 1,600 sf target, 2-car attached garage | 52 x 32 ft body + 22 ft garage; net 1,547 sf (-3 %) | 55 pass, 0 fail, 2 info |
| 2-story, 4 bd / 2.5 ba, 2,400 sf | 46 x 28 ft body + garage; net 2,389 sf (-0.5 %); U-stair | 83 pass, 0 fail, 4 info |
| 2-story, 4-unit apartment, 2 bd / 1 ba units (900 sf) | 69 x 32 ft; unit rooms 3,572 sf (-0.8 %); straight stair core | 134 pass, 0 fail, 4 info |

Negative tests prove the checks can fail (a shrunken bedroom window fails egress, a 2.9 ft hall fails R311.6, a too-small lot is reported, missing brief fields return questions).
DXF files re-open in ezdxf with the expected layers and ft-in dimension text; DWG round trip through LibreDWG keeps every entity; IFC re-opens in IfcOpenShell (64 walls, 20 spaces, 2 storeys for the 2-story house); GLB re-loads in trimesh.

**IRC sanity check** (`design_from_brief/checks.py`): R304 room area/dimension, R305 ceiling height, R310 egress opening per bedroom (net clear **estimated** from nominal window size),
R311.6 hall 36 in, R311.7 stair width/riser/tread/fit, R311.2 exit door, R303 light and ventilation, reachability from the entry, brief adjacencies; smoke/CO alarm counts as information.
It uses 2021-style numbering; the 120 sf "one large room" rule of older editions is **not** applied. Items marked `verify` are recalled from the code, not re-read against a licensed copy.

**Honest limits of the generator** - read before promising a client anything:
- Rectangular banded plans only; 1-2 stories; no basements, L/U-shaped footprints, split levels, porches, bay windows, vaulted ceilings, or corner lots. Duplex/townhouse, 3+ story and mixed-use are roadmap.
- Bedrooms have no drawn closets (reach-in closets assumed in-room); kitchen/bath/laundry fixtures are symbols, not layouts; no furniture.
- Stairs are schematic (U with landing / straight); structure, MEP, energy code, fire-resistance ratings and accessibility (Fair Housing, ADA) are **not** designed.
- Elevations are massing with hidden-line removal, gable roofs only; the section is one cut chosen automatically (through the stair when there is one).
- Target area is met to within a few percent; wall thickness 6 in exterior / 4.5 in interior; dimensions are to wall centrelines.
- Setbacks and street side are assumptions to be replaced by the real zoning and survey. The brief's `adjacencies` are honoured only for the pairs the generator knows (kitchen-living/dining/family, master-ensuite, garage-laundry).
- The DXF/DWG/IFC/GLB were verified with open tools only - **not opened in AutoCAD, Revit, ArchiCAD, SketchUp or Navisworks.**

## drawing_set.py - reading drawing sets

`index` finds, per page, the sheet number (A1.1 / A-101 / S2.0 style), title, discipline, scales (`1/4" = 1'-0"`, `1:48`, `NTS`), page size and tables; classifies door / window / room-finish /
beam / footing schedules by header words and writes each as CSV; cross-checks a sheet-index table against the pages actually present. `crops` renders any page region to PNG for a vision model.
**Tested** on a synthetic 4-sheet set (including a listed-but-missing sheet) and on the toolkit's own generated PDF. **Not tested** on real CAD/Revit sets or scans - table detection and title-block
heuristics will need tuning on real sets; scanned (image-only) pages are flagged `scanned_suspect` and need crops + OCR / a vision model. Rendering uses pypdfium2; text, tables and vector paths use pdfplumber / pdfminer.six (see `THIRD_PARTY_LICENSES.md`).

## us_takeoff.py

Functions with every assumption printed in the output row (waste 5-10 %, spacing, thicknesses, 3 ft stem walls, 2x6 exterior / 2x4 interior walls at 16 in OC, trusses at 24 in OC). The arithmetic is hand-checked
(`tests/test_takeoff.py`: 30x40x4" slab = 14.81 CY, #4 = 0.668 lb/ft, 20 ft wall = 16 studs, 1,000 sf drywall = 35 sheets, ...). `from_plan` gives a rough schematic takeoff of a generated house; it does **not**
deduct openings from stud counts, size headers, or price anything. A bid needs a real estimator.

## How a Grok Bot uses this repo

1. Skill `civil-engineer-toolkit-setup`: ask the owner's permission, `git clone https://github.com/monetizationgateway/civil-engineer-bot-toolkit` into the bot's workspace, run `./install.sh --test`, report what passed.
2. Owner describes a building in words -> skill `design-from-brief` writes `brief.json`, asks follow-ups, runs `python -m design_from_brief`, shows the PNGs and the code-check results, offers revisions.
3. Owner sends a drawing set -> skill `drawing-study` runs `drawing_set.py index`, crops what it must read visually, reports discrepancies and provisional figures (never edits a BOQ unasked).
4. Skill `code-checks-and-takeoff` runs takeoff and code checks: built-in US and Indian calculators, and other codes from the published text.
5. Skill `cad-and-bim-interop` exports DXF/DWG/IFC; AutoCAD `accoreconsole` scripts run **only on the owner's PC and only after approval**.
Template skill drafts live outside the repo (`template-skills/`), by design: the bot never saves skills itself.

## Roadmap (not built)

- Duplex / townhouse / 3+ story walk-up / mixed-use generators; basements; L-shaped and corner-lot footprints; porches, decks, bay windows; closets and fixture layouts; roof plans with hips and valleys.
- Framing: joist/rafter layouts, headers per IRC span tables (R602.7), shear-wall lines, foundation plan; real structural calcs belong to the engineer of record.
- Drawing-set reader: title-block templates per firm, schedule column mapping to a typed model, door/window tag-to-plan cross-checks, scale calibration from dimension strings, revision/addendum diffing, scanned-set OCR pipeline.
- Takeoff: opening deductions, headers/blocking, insulation, siding, flooring, cost databases (RSMeans-style) - needs a licensed data source.
- Code: IRC span tables, energy code (IECC) envelope check, IBC egress/occupant load for small commercial, accessibility (ICC A117.1), local amendments by jurisdiction, seismic/wind maps by site.
- Imperial LandXML, US-survey-foot GIS, Revit/ArchiCAD round trips tested in the real applications, BIM Collaboration Format.

## Tests

`python tests/run_all.py` (no pytest needed; `-k name` filters). 42 tests: US code helpers vs hand calculations; takeoff arithmetic; drawing-set reader on a synthetic set; design_from_brief end to end
(3 briefs, outputs, negative cases, revision, DXF/DWG/IFC/GLB round trips); regional tools (IS 10262 Annex A, bar-bending hand check, Sasse Tab. 23 comparison); interop round trips.
Known gap recorded by a test: DEWATS COD removal for the Sasse Tab. 23 example is 33.8 % vs the printed 35 % (volume +3 %) - the tool's formulas are transcribed, the printed example appears to round.

## Licence

MIT for this repository's code (`LICENSE`). Third-party packages (including LibreDWG, GPL-3.0, run as an external binary, and xerparser, GPL-3.0, optional and tests-only) are in `THIRD_PARTY_LICENSES.md`.
