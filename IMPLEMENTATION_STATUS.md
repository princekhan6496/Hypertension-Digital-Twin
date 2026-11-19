# Implementation status and data provenance

## Implemented in this revision

- Patient tracking: profile, BP, weight, food logging (create/list/update/delete), activity, sleep, stress, medication records, taken/missed adherence history, and medication-record archive (archive does not alter a prescription).
- Patient insights: longitudinal BP/weight trend analysis with explicit data gates and caveats, personalized rule-based reminders, current digital-twin snapshot, daily nutrition aggregation, saved simulation history, and authenticated CSV history export.
- Doctor workspace: assigned-patient access control, patient BP/weight charts and clinical context, clinical observations, dated follow-up recommendations, diet-plan review actions, and patient lifestyle/nutrition histories.
- Admin workspace: user/role management, doctor-patient assignment, food catalogue add/delete safeguards, audit logs, prediction visibility, and a model registry that cannot mark a model clinically validated from the UI.
- Local demo: seeded admin, doctor and patient accounts; doctor assignment; patient profile; medication and clinician demo records; and 30 days of synthetic BP, weight, meals, activity, sleep, stress and adherence history.
- Data export: patient can download their own CSV history. Food daily summary and simulation history have dedicated API endpoints.
- IFCT workflow: an importer for an authorized, normalized CSV with nutrient validation, source provenance, energy kJ-to-kcal conversion and optional micronutrients.

## Explicitly not represented as complete/validated

- The included demo food catalogue is illustrative only. It is not NIN/IFCT data.
- No copy of IFCT tables is bundled. The official IFCT publication restricts electronic storage/reproduction for creating a product without prior written permission. The importer is ready for an authorized source file; written permission and a validated food-code/region mapping remain prerequisites.
- The diet planner is a deterministic local heuristic, not an OR-Tools optimizer or a clinician-approved diet prescription. Its outputs inherit the source quality of each food record and require professional review.
- BP trend/multisignal outputs are exploratory, not clinically validated, and do not provide a diagnosis or risk probability. Synthetic demo records are not evidence and must not be used for clinical training or validation.
- Frontend production build and full browser end-to-end test were not verified because npm dependency installation timed out in this environment. TSX syntax was parsed successfully; run the commands below on a machine with npm registry access.

## Verification performed

- Backend test suite: 13 passed.
- Python compileall: passed.
- Demo seed run twice against a test SQLite database: stable role/user and longitudinal-record counts.
- Default bundled SQLite demo database: 3 users, 1 patient, 1 doctor, 1 assignment, 60 BP readings, 30 weights, 120 food entries, and 30 each activity, sleep, stress and medication-adherence records.
- All three seeded accounts logged in successfully; patient dashboard, food summary, doctor patient list/detail, and admin overview returned HTTP 200.
- Frontend TSX/TS source syntax parsing: passed. Full `npm run typecheck` and `npm run build`: pending local dependency installation.

## Local frontend verification

```bash
cd frontend
npm install
npm run typecheck
npm run build
```
