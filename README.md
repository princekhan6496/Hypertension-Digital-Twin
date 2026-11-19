# Personalized Health Digital Twin Platform

A local-first health tracking and clinician collaboration application with general health/weight management and hypertension tracking pathways.

## Architecture

- `backend/`: FastAPI modular monolith, SQLAlchemy models, JWT authentication, local calculation and meal-selection services.
- `frontend/`: Next.js 14 App Router, TypeScript, Tailwind, Recharts and Lucide.
- Database provider is selected by `backend/.env` (`DATABASE_URL`). PostgreSQL/Supabase is supported; SQLite is only the example local-development default.
- No Docker, paid API, LLM, Redis, external model endpoint or background worker is required.

## Requirements

- Python 3.11+
- Node.js 20+
- No database server required for local development (SQLite is bundled with Python). PostgreSQL is optional.

## Backend setup (Windows PowerShell)

```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
# Set SECRET_KEY to a long random value. SQLite is already configured for local-only use.
alembic upgrade head
python -m app.seed
uvicorn app.main:app --reload --port 8000
```

The example `.env` uses SQLite. If your project is already connected to Supabase, keep your existing `backend/.env` and its `DATABASE_URL` unchanged; do not copy `.env.example` over it. No medical device, Bluetooth connection, paid API or cloud inference is used. `Base.metadata.create_all` also ensures tables exist on startup.

## Create a doctor or admin account

Run in a second backend terminal after activating the virtual environment:

```powershell
$env:BOOTSTRAP_EMAIL="admin@example.com"
$env:BOOTSTRAP_PASSWORD="use-a-long-unique-password"
$env:BOOTSTRAP_ROLE="admin"
$env:BOOTSTRAP_NAME="Platform Admin"
python -m app.bootstrap_user
```

Set `BOOTSTRAP_ROLE` to `doctor` to create a doctor. Patient accounts register through the UI. A doctor can be assigned a patient using the protected `POST /api/doctor/assignments` endpoint. An admin can promote a user using `POST /api/admin/users/{user_id}/role?role=doctor`.

## Frontend setup

```powershell
cd frontend
npm install
# Optional: create .env.local with NEXT_PUBLIC_API_URL=http://localhost:8000
npm run dev
```

Open `http://localhost:3000`. API docs: `http://localhost:8000/docs`.

## Verification

```powershell
# Backend
cd backend
pytest -q
python -m compileall app

# Frontend
cd ..\frontend
npm run typecheck
npm run build
```

## Implemented capabilities

- Patient registration/login, profile onboarding and role-based authorization.
- Weight, BP, food, activity, sleep, stress and medication logging.
- BMI, Mifflin-St Jeor BMR and activity-adjusted TDEE calculations when required inputs are present.
- Local Indian food catalogue with per-record provenance/quality labels; starter values are illustrative estimates and must not be represented as verified ICMR-NIN data.
- Deterministic rule-based meal plan generation with dietary/allergy filters and conservative potassium filtering when a restriction is recorded.
- Digital twin snapshot refresh on new observations; original observations are retained.
- Weight what-if scenario using a disclosed static energy-balance approximation; hypertension simulations deliberately do not invent individual BP effects.
- Prediction service status that reports unavailable/insufficient data rather than fabricating clinical risk scores or forecast values.
- Doctor patient assignment and access-checked patient overview/recommendation APIs.
- Admin user, food, model-version and audit-log APIs.
- Audit events for key account, profile, observation, simulation and administration actions.

## Important limitations

This is a functional software foundation, not a clinically validated medical device or a production-certified EHR. The included food catalogue is seeded with illustrative estimates, not a licensed/imported ICMR-NIN IFCT dataset. The meal generator is a deterministic heuristic, not a formally optimized clinical diet. Budget and region are stored but not yet constraints in the generator. Hypertension prevention risk scoring and BP forecasting are explicitly unavailable until suitable validated datasets, model governance and external validation exist. The UI is intentionally focused; some advanced administration and doctor workflows are available through documented API endpoints and need dedicated screens before a production rollout. JWT is stored in browser localStorage for this development build; production should use secure HttpOnly cookies, HTTPS, CSRF controls, rate limiting, secrets management, backups, monitoring and a formal privacy/security review.

## Safety

The platform is for logging, education and clinician collaboration. A single BP reading does not diagnose hypertension. Never start, stop or change medication based on this application. For a BP reading at or above 180 systolic or 120 diastolic, repeat after resting and seek urgent medical advice if it remains that high; emergency symptoms such as chest pain, breathlessness, weakness, vision changes or severe headache require emergency care.

## Data model

The initial Alembic revision creates the normalized tables: `users`, `patients`, `patient_profiles`, `doctors`, `doctor_patient_assignments`, `weight_history`, `blood_pressure_logs`, `foods`, `food_nutrients`, `recipes`, `daily_food_logs`, `diet_plans`, `diet_plan_items`, `activity_logs`, `sleep_logs`, `stress_logs`, `medication_records`, `medication_adherence_logs`, `clinical_observations`, `doctor_recommendations`, `digital_twin_states`, `predictions`, `model_versions`, `simulation_runs`, `simulation_results`, and `audit_logs`. Doctor and patient identity/authentication are anchored to `users`; patient/doctor-specific metadata lives in their respective profile tables.

## Configuration

For a new local setup, copy `backend/.env.example` to `backend/.env`. For an existing Supabase setup, do not overwrite your current `.env`; retain its PostgreSQL/Supabase `DATABASE_URL` and secret. Set a strong unique `SECRET_KEY` before deployment. Copy `frontend/.env.example` to `frontend/.env.local` if the API is not running at `http://localhost:8000`.


## Verification performed in the build environment

- Clean SQLite Alembic migration: passed.
- Seed script: passed (22 illustrative food records).
- Backend test suite on a deleted/fresh SQLite database: 6 passed. Pytest now seeds the 22-record reference catalogue automatically through `tests/conftest.py`; no manual seed command is required before running tests.
- Python compile/import checks: passed.
- FastAPI OpenAPI document: generated successfully (34 route paths at the time of verification).
- Frontend TS/TSX syntax transpilation: passed for all authored TypeScript files.
- TypeScript/TSX syntax transpilation: 8 authored files, 0 syntax diagnostics. Full semantic typecheck and production build remain unverified: `npm install` timed out, and running global `tsc` without installed project dependencies produced missing-module/type errors. Run `npm install`, `npm run typecheck` and `npm run build` on a machine with npm registry access.
- PostgreSQL integration: not run because a PostgreSQL server was not available in the build environment. The verified database path was SQLite; use PostgreSQL before production use.

## Longitudinal Health Intelligence (enhanced)

The Digital Twin screen now renders a patient-facing intelligence view instead of a raw JSON snapshot. It includes:

- Prevention vs. management pathway based on the patient's recorded diagnosis status.
- Modifiable-factor review using available BP, BMI, sodium diary, sleep, activity and stress observations.
- BP and weight history charts.
- Gated exploratory 7/14/30-day robust trend extrapolations (only after a minimum history is present).
- Expanding-window, one-step-ahead historical backtest MAE/RMSE for the simple trend baseline.
- Explicit missing-data states; no fabricated risk percentage or future value when history is insufficient.

**Clinical limitation:** This is not a validated clinical prediction model. The trend baseline is a descriptive research/monitoring aid, not a treatment tool. Historical backtest metrics are patient-history fit metrics, not clinical validation or evidence of future accuracy. Do not use it to diagnose hypertension or alter medication.

### Generate an isolated 35-day synthetic demo patient

From `backend/` with the virtual environment active:

```powershell
$env:DEMO_EMAIL="demo.patient@example.com"
$env:DEMO_PASSWORD="DemoOnly@123456"
python -m scripts.generate_demo_month
```

Log in with that account to see 35 days of synthetic BP, weight, activity, sleep and stress records. All generated observations are explicitly labelled `SYNTHETIC DEMO DATA — NOT A REAL MEASUREMENT`. This checks UI, analytics and backtesting plumbing only; it must never be used as clinical training/validation evidence. The script refuses to overwrite an existing demo account.

### Import ICMR-NIN IFCT 2017 values from a prepared CSV

Official IFCT 2017 is a composition reference for 528 key raw foods, not a ready-made complete database of every cooked Indian recipe. Use the official NIN publication and confirm its terms/attribution before importing or redistributing values. A CSV template is provided at `backend/scripts/ifct_import_template.csv`.

Required columns: `food_name,category,energy_kcal,protein_g,carbs_g,fat_g,fiber_g,sodium_mg,potassium_mg`. Values must be per 100 g edible portion. After preparing the CSV from the official source:

```powershell
python -m scripts.import_ifct_csv path\to\ifct_foods.csv
```

Imported rows are marked `source_imported` and carry source provenance. Check mappings, units, blank values and source entries before clinical use. Do not fill missing IFCT values with guesses. Composite recipes need recipe-level ingredient/yield calculations or a separate documented recipe source; IFCT raw-food values are not automatically the nutrient composition of cooked dishes.

References:
- ICMR-NIN IFCT/NVIF downloads: https://www.nin.res.in/downloads/
- ICMR-NIN Dietary Guidelines for Indians 2024: https://www.nin.res.in/dietaryguidelines/pdfjs/locale/DGI_2024.pdf
- Indian Nutrient Databank study (raw foods and Indian recipes): https://pmc.ncbi.nlm.nih.gov/articles/PMC11277795/

### New endpoint

`GET /api/patient/intelligence` (patient JWT required) returns prevention-factor review, BP/weight history, forecast readiness, trend projections and walk-forward backtest metrics. Data is scoped to the authenticated patient.


## Manual BP entry and local multi-signal analysis

- BP is entered manually in **Weight & BP**. Each submission is stored as a timestamped, append-only observation in the local SQLite database; no monitor, wearable, Bluetooth or other device is connected.
- Optional pulse can be entered with systolic/diastolic values. Keep the measurement routine consistent (seated rest, correct cuff, repeat readings as advised by a clinician).
- The Digital Twin includes a local CPU-only multi-signal Ridge regression baseline. It can use previous BP, recent BP averages, food-log sodium, activity minutes, sleep, stress, weight observations and medication-adherence logs when there is adequate coverage. Missing lifestyle inputs are not silently treated as zero.
- It requires at least 28 distinct BP days and sufficient chronological examples before producing a forecast. It reports expanding-window chronological backtest error and feature coverage. Forecasts assume recent lifestyle inputs remain similar; this is not a causal intervention model or a clinically validated predictor.
- Install the additional local dependency with `pip install -r requirements.txt`. The forecasting code makes no network calls and does not load a GPU model.
- The 35-day synthetic demo account only tests the software pipeline. It is not clinical evidence, cannot demonstrate real-world accuracy and must remain separate from real patient records.

## Personalized hypertension care workflow (added)

- `GET /api/patient/recommendations` now returns patient-specific, guideline-informed actions derived from the patient's recent BP, food sodium, activity, sleep, stress and medication-adherence records, plus doctor-entered recommendations and meal-plan statuses.
- Recommendations include priority, the observed trigger, a suggested action, evidence context and status. They are transparent rules, not a diagnosis, causal estimate or prescription.
- Meal-plan generation now creates a `pending_review` draft. It is not presented as a doctor-approved prescription.
- Assigned doctors can inspect draft plans using `GET /api/doctor/diet-plans/{patient_id}` and review them using `POST /api/doctor/diet-plans/{plan_id}/review?decision=approve|request_changes|reject`.
- The patient Care plan view separates automatically generated actions from doctor-entered recommendations and shows diet-plan review status.
- Doctor review endpoints enforce the existing patient assignment check and create audit events.
- Reference thresholds currently used by the transparent rules: 2,000 mg/day sodium reference, 150 minutes/week moderate activity reference, and a 7-hour sleep review threshold. These are screening prompts, not individualized medical orders; renal disease, medication and other contraindications require clinician review.

This upgrade does **not** claim that the current BP model is clinically validated or replace it with the architectures from published papers. Published model architectures require their exact input variables, training cohort, preprocessing, weights/coefficients and validation protocol to reproduce. The current local Ridge baseline remains explicitly exploratory until a faithful implementation and independent evaluation are completed. Do not describe the current system as a clinically proven predictor.

### Stress check-ins

Patients can now record a self-reported stress score (1–10) with an optional note from **Activity & sleep**. The score is used as contextual input to the local insight and multi-signal monitoring pipelines; it is not a mental-health diagnosis. Missing stress logs remain missing rather than being interpreted as zero.

## Demo environment (all roles + 30-day synthetic timeline)

A pre-seeded SQLite database is included for local demonstration. It contains one admin, one doctor and one patient, with the doctor assigned to the patient. The patient has 30 days of synthetic BP, weight, food, activity, sleep, stress and medication-adherence records. Recreate the data at any time from `backend/`:

```bash
python -m scripts.seed_demo_environment
```

Demo accounts (all use the password `DemoOnly@123456`):

| Role | Email |
|---|---|
| Admin | `admin@healthtwin.demo` |
| Doctor | `doctor@healthtwin.demo` |
| Patient | `patient@healthtwin.demo` |

To rebuild the synthetic patient history from scratch while preserving the demo admin/doctor identities:

```bash
DEMO_RESET=1 python -m scripts.seed_demo_environment
```

Windows PowerShell equivalent:

```powershell
$env:DEMO_RESET="1"
python -m scripts.seed_demo_environment
Remove-Item Env:DEMO_RESET
```

**Synthetic data warning:** the demo patient's measurements, adherence and clinician notes are fabricated for software testing. They are not real patient records, treatment outcomes, model-training evidence, or clinical validation. Do not use the demo credentials or database in production.

## Indian food composition data and NIN/IFCT import

The starter catalogue is a small illustrative demo catalogue. Its values are explicitly marked `demo_estimate`; it is **not** the National Institute of Nutrition dataset and must not be described as IFCT data.

The official source is the ICMR–National Institute of Nutrition, *Indian Food Composition Tables 2017* (IFCT 2017):

- Official NIN downloads page: https://www.nin.res.in/downloads/
- Official IFCT 2017 PDF: https://www.nin.res.in/ebooks/IFCT2017.pdf

The publication's copyright notice restricts storing/reproducing the tables electronically to create a product without prior written permission. Therefore, the repository does not bundle a copied IFCT dataset or a third-party mirror. Obtain written permission and prepare an authorized normalized CSV using `backend/scripts/ifct_import_template.csv`. Use per-100-g edible-portion values, preserve the source food code/region/preparation mapping in your own import records, and convert IFCT energy from kJ to kcal only once.

```bash
# from backend/; requires authorized IFCT-derived data and written permission
python -m scripts.import_ifct_csv path/to/authorized_ifct_foods.csv --confirm-authorized-use
```

The importer validates required fields and non-negative nutrient values, records IFCT 2017 provenance, and supports optional minerals/vitamins. It does not download, scrape, or invent official NIN values. Verify the mapping and source page before clinical use. Food composition values do not replace dietitian review; potassium restrictions and kidney disease require individualized clinical review.

## Additional patient endpoints

- `GET /api/patient/food/daily-summary?days=30` — daily logged nutrient totals.
- `GET /api/patient/report.csv` — authenticated CSV export of the patient's own longitudinal records.
- `GET /api/patient/simulations` — saved what-if simulation history.

Doctor patient detail now includes BP/weight plus activity, sleep, stress and food histories. Doctors can record clinical observations and dated follow-up recommendations. All patient access remains assignment-scoped.

## Verification status

Backend integration suite: **13 tests passing** in the development environment. The demo seeder was run twice against a clean test database and produced stable counts (3 users, 1 patient, 1 doctor, 60 BP readings, 30 weights, 120 food entries, and 30 each activity/sleep/stress/adherence records). Frontend dependency installation timed out in this environment, so a production Next.js build/typecheck could not be verified here. Run `npm install` then `npm run typecheck` and `npm run build` in `frontend/` before deployment.

This project is a tracking and educational decision-support prototype. Forecasts are exploratory, not clinically validated; no hypertension diagnosis, risk probability, or medication adjustment is provided.


## Advanced digital twin modules

- Rate-pressure product is calculated only when pulse is present on the same latest BP reading.
- SHAP LinearExplainer provides feature attribution for the local Ridge model when the SHAP dependency and sufficient model data are available.
- Editable BP what-if endpoint: `POST /api/patient/intelligence/what-if`. It compares user-entered lifestyle values against the patient's recent model baseline without saving or changing health records. Outputs are observational model sensitivity, not causal treatment effects.
- Two-element Windkessel simulator: `POST /api/patient/windkessel`; the Simulations screen includes inputs and a pressure-waveform display. It uses explicitly supplied resistance, compliance, stroke volume and heart rate. It is a theoretical forward model, not calibrated from cuff readings.
- Clinical hypertension risk is deliberately unavailable until a population-appropriate labelled dataset, prediction horizon, external validation and calibration are available. No risk percentage is fabricated.

Keep the existing Supabase `.env`; this upgrade does not require a database migration and does not alter existing patient records. See `IMPLEMENTATION_UPDATE.md` for scope and verification.
