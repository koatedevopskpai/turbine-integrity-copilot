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

## Safety-relevant changes in superseded versions

- **Converter isolation 1.0 -> 2.0:** 1.0 required PPE and a lock/tag but no proved-dead check at the point of work. 2.0 requires AC/DC lock-out/tag-out and a proved-dead hold point before work starts.
- **Blade confined-space entry 1.0 -> 2.0:** 1.0 tested the atmosphere at entry only. 2.0 requires continuous gas monitoring and explicit rescue-team briefing and permit-close hold points.

## Authorship and review record

- **Drafted by:** OpenCode (AI), from the `mock-procedures` brief, on 2026-12-29.
- **Self-check:** schema, step ordering, approved-version uniqueness, superseded links and safety hold points are checked by `tests/test_procedures.py`.
- **Independent human review:** not yet performed. The `approver` field names a fictional mock engineer for workflow testing only; it does not represent a real or competent approval.
- **Merge review:** an agent or human reviewer should record their own review outcome before these fixtures are cited as evidence. The content is fictional; tests show the mechanism works, not that the steps are correct.

## Intended use

- Look up the single `approved` procedure by `task_type` and `asset_model`; never select a `superseded` version for work.
- Use its `required_steps` as the expected safety and task steps for the workflow, and its `hold_point` flags for approval pauses.
- Keep these records separate from the retrieval corpus; procedure selection is a deterministic lookup by task type, not a search result.
- Future graph work should quote safety text verbatim from the approved procedure and show missing required steps.

## Deliberate limits

- The procedures contain no blade-root bolt torque value and no gearbox warranty period; existing evaluation tests expect those questions to remain unanswerable.
- The fixture has only four hazard tags and six task types.
- No real manufacturer, standard, part number or validated procedure is represented.
