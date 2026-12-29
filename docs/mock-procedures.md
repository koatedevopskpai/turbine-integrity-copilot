# Mock manufacturer procedures

> **Fictional data.** These procedures describe a fictional turbine model, `NW-MOCK-3000`, used for the fictional assets `WT-01` to `WT-06`. They are AI-drafted workflow fixtures for testing approved-only lookup, quoted evidence and required-step checks. They are **not** real manufacturer instructions, have not been validated by a competent engineer, and must not be used for real work.

## Files and versions

One JSON file per procedure version in `data/procedures/`. Every record has `mock: true`.

| ID | Version | Task type | Status | Effective date | Superseded by |
|---|---|---|---|---|---|
| `MOCK-NW3000-CONV-ISO-1.0` | 1.0 | `converter_isolation` | superseded | 2025-10-01 | `MOCK-NW3000-CONV-ISO-2.0` |
| `MOCK-NW3000-CONV-ISO-2.0` | 2.0 | `converter_isolation` | approved | 2026-11-15 | — |
| `MOCK-NW3000-IGBT-REPLACE-1.0` | 1.0 | `igbt_module_replacement` | approved | 2026-09-01 | — |
| `MOCK-NW3000-YAW-INVEST-1.0` | 1.0 | `yaw_fault_investigation` | approved | 2026-09-15 | — |
| `MOCK-NW3000-LE-REPAIR-1.0` | 1.0 | `leading_edge_repair` | approved | 2026-09-01 | — |
| `MOCK-NW3000-LIGHTNING-REPLACE-1.0` | 1.0 | `lightning_receptor_replacement` | approved | 2026-10-01 | — |
| `MOCK-NW3000-BLADE-CSE-1.0` | 1.0 | `blade_confined_space_entry` | superseded | 2025-11-01 | `MOCK-NW3000-BLADE-CSE-2.0` |
| `MOCK-NW3000-BLADE-CSE-2.0` | 2.0 | `blade_confined_space_entry` | approved | 2026-11-15 | — |

## Schema

Required fields per file:

`id`, `version`, `status` (`approved` or `superseded`), `effective_date`, `superseded_by` (id or `null`), `asset_model`, `task_type`, `title`, `author`, `approver`, `mock`, `change_note`, `hazards`, `required_steps`.

`hazards` is a subset of `work_at_height`, `confined_space`, `electrical`, `lone_working`.

Each step has `step_id`, contiguous `order` starting at 1, `kind` (`safety` or `task`), `hold_point` (boolean) and `text`.

## Safety requirements

- Every procedure that uses harness, lanyard, lifeline or tether equipment has a before-use safety step requiring **visual inspection** of the equipment and confirmation that its **safety inspection tag is present, verified and in date**; defective or out-of-date equipment is quarantined. This is a hold point before the team uses the equipment.
- Every `blade_confined_space_entry` version requires **continuous gas monitoring for the whole confined-space entry** and requires work to stop and **recovery to be initiated immediately** if any monitored reading goes outside its acceptable limits (oxygen too low or too high, or flammable or toxic gas above its maximum).

## Safety-relevant changes in superseded versions

- **Converter isolation 1.0 -> 2.0:** 1.0 required PPE and a lock/tag but no proved-dead check at the point of work. 2.0 requires AC/DC lock-out/tag-out and a proved-dead hold point before work starts.
- **Blade confined-space entry 1.0 -> 2.0:** both versions require tether equipment inspection and tag checks, continuous gas monitoring and threshold-triggered recovery. 2.0 adds explicit rescue-team briefing and permit-close hold points.

## Authorship and review record

- **Drafted by:** OpenCode (AI), from the `mock-procedures` brief, on 2026-12-29.
- **Revised by:** OpenCode (AI), on 2026-12-29, at the project owner's request to add tether inspection/tag checks, continuous gas monitoring and threshold-triggered recovery.
- **Self-check:** schema, step ordering, approved-version uniqueness, superseded links, safety hold points, tether checks and confined-space monitoring/recovery are checked by `tests/test_procedures.py`.
- **Independent human review:** completed by the project owner on 2026-12-29; the record is below.
- **Merge review:** an agent or human reviewer should record their own review outcome before these fixtures are cited as evidence. The content is fictional; tests show the mechanism works, not that the steps are correct.

## Human review record (project owner, 2026-12-29)

I reviewed the mock procedure set for all six task types, including both versioned chains (converter_isolation and blade_confined_space_entry). I checked that each task type has exactly one approved version, superseded versions link to the approved successor and differ in a safety-relevant way, hazards come from the agreed set, required steps are ordered and typed, and every procedure has at least one safety hold point.

For the confined-space procedures I specifically required and checked:

- before any harness, lanyard, lifeline or tether equipment is used, a visual inspection and a verified, in-date safety inspection tag, recorded at a hold point;
- continuous gas monitoring throughout the confined-space entry;
- stop work and immediate recovery if any monitored reading goes outside its acceptable limits — oxygen too low or too high, or flammable or toxic gas above its maximum — not only when a minimum threshold is reached.

I also required the same tether visual-inspection and in-date safety-tag check in the other at-height procedures. I asked OpenCode to implement these changes and add tests, and I reviewed the resulting wording and test coverage.

I did not edit the JSON files by hand; the changes were implemented by OpenCode at my direction.

I accept the procedures as fictional test data for workflow testing: approved-only selection, quoted evidence, required-step and hold-point checks. I do not accept them as validated manufacturer procedures or safe work instructions for real use. I did not validate the technical accuracy of individual steps against a real manufacturer or standard. The AI-drafted authorship, fictional approver, mock: true flags and non-production disclaimer must remain.

## Intended use

- Look up the single `approved` procedure by `task_type` and `asset_model`; never select a `superseded` version for work.
- Use its `required_steps` as the expected safety and task steps for the workflow, and its `hold_point` flags for approval pauses.
- Keep these records separate from the retrieval corpus; procedure selection is a deterministic lookup by task type, not a search result.
- Future graph work should quote safety text verbatim from the approved procedure and show missing required steps.

## Deliberate limits

- The procedures contain no blade-root bolt torque value and no gearbox warranty period; existing evaluation tests expect those questions to remain unanswerable.
- The fixture has only four hazard tags and six task types.
- No real manufacturer, standard, part number or validated procedure is represented.
