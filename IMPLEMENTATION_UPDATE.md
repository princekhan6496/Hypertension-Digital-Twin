# Digital Twin technical upgrade — November 2026

## Implemented

- **Rate-pressure product (RPP):** calculated using the pulse saved with the same latest BP observation. If that reading has no valid pulse, RPP is null; the system never pairs a newer SBP with an older pulse.
- **SHAP explainability:** `shap.LinearExplainer` now attributes the local Ridge model's systolic and diastolic outputs in the fitted, transformed feature space. The API explicitly reports SHAP unavailable if explanation computation fails.
- **Editable BP what-if:** `POST /api/patient/intelligence/what-if` accepts sodium, activity, sleep, stress, weight and medication-adherence values where the patient has adequate recent feature coverage. It compares baseline and scenario model outputs without changing health records or saving a simulation. Missing/unavailable inputs are rejected.
- **Two-element Windkessel forward simulator:** `POST /api/patient/windkessel` accepts explicit resistance, compliance, stroke volume and heart rate; numerically simulates a beat and returns SBP, DBP, pulse pressure, time constant, cardiac output and a plot-ready waveform. A UI is available under **Simulations**.
- **Clinical hypertension risk gate:** `GET /api/patient/hypertension-risk` and `/api/patient/intelligence` return an explicit unavailable status with no risk percentage. Required validation conditions are listed by the endpoint.
- **Weight what-if:** existing simplified energy-balance scenario remains available.

## Modelling boundaries

- The Windkessel simulator is a theoretical forward model. Parameters are manually supplied; they are not inferred from cuff BP. The output is not patient-calibrated or a clinical prediction.
- SHAP describes the fitted observational Ridge model. It does not establish causation or expected treatment effects.
- BP what-if deltas are model sensitivity comparisons only, not clinical effects.
- A validated hypertension risk score cannot responsibly be produced without an appropriate labelled population dataset, defined outcome/horizon, patient-level temporal validation, external validation and calibration/subgroup assessment. The endpoint is implemented as an explicit unavailable gate rather than a fabricated score.

## Verification

- Backend: **20 tests passed**.
- Python compile check: passed.
- OpenAPI generation: passed; 46 paths, including all three new endpoints.
- Frontend TS/TSX syntax transpilation: 7 files, 0 syntax diagnostics.
- Full frontend typecheck and production build: not verified. `npm install` timed out in this environment; run `npm install`, `npm run typecheck`, and `npm run build` on a machine with npm registry access.
- Supabase live integration was not run here. No schema migration was added and no Supabase records were modified.

## Supabase safety

Keep the existing `backend/.env` and its `DATABASE_URL` unchanged. Do not copy `.env.example` over an existing `.env`, and do not run demo seeding/reset commands against the Supabase database. These code changes use existing tables and require no Alembic migration.
