# Comprog_Final_Castillo

## BIO-01 Heart Rate Recovery Research Workspace

**Computer Programming 1 · Activity 10 Flask extension**

**Researcher:** Riel Jake Castillo · **Student number:** TUPM-26-7929

**Section:** Same as Wendel Antaran; the exact section identifier was not present in the project materials.
**Working topic:** Biomedical and Wearable Systems (BIO) · **Concept 01:** Heart Rate Recovery

This Flask/Jinja app includes CSRF-protected forms, private SQLite accounts and dataset uploads, Flask-Login sessions, Werkzeug password hashes, a reproducible NumPy-based data pipeline, three static SVG plots, and two controllable animations made from the selected uploaded measurements. `app.py` remains the entry point.

**Research status: proposal only.** No study data are included, instructor verification is pending, and there are no empirical results. The candidate UCI PAMAP2 dataset contains measured heart rate and activity labels, but its published description does not establish protocol-defined recovery intervals; it must not be used to claim a heart-rate recovery outcome unless that evidence is verified. See [`static/docs/PROJECT_PROPOSAL.md`](static/docs/PROJECT_PROPOSAL.md). An IEEE paper outline is provided at [`static/docs/IEEE_PAPER_DRAFT.md`](static/docs/IEEE_PAPER_DRAFT.md); its results and conclusions remain intentionally unfilled.

## Run locally on Windows

From this directory in PowerShell:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:SECRET_KEY = [guid]::NewGuid().ToString("N")
python app.py
```

Open [http://127.0.0.1:5000/](http://127.0.0.1:5000/) and create a local account. Keep the secret key private; the built-in fallback is for local development only. For deployment, configure a strong `SECRET_KEY`, HTTPS, and `COOKIE_SECURE=1`. Use `FLASK_DEBUG=1` only for deliberate local debugging.

The SQLite account database and uploaded CSV files live under `instance/` (`instance/app.db` and `instance/research_data/`) and are ignored by Git. Do not commit credentials, account databases, private user records, or restricted datasets.

## Upload format and analysis

Upload UTF-8 CSV files up to 10 MB / 50,000 rows. Required columns:

```csv
participant_id,session_id,time_seconds,heart_rate_bpm,activity_phase
P01,S01,0,92,exercise
P01,S01,60,148,exercise
P01,S01,120,145,recovery
P01,S01,180,118,recovery
```

The example is a **format illustration only**, not a supplied study dataset or a recommended physiological trace. Replace it only with approved measured data.

- `participant_id`, `session_id`: stable identifiers for a participant and recording session.
- `time_seconds`: elapsed seconds on the same session clock, starting at zero or later.
- `heart_rate_bpm`: finite measured heart rate from 20–250 bpm.
- `activity_phase`: `exercise`, `recovery`, or `rest`. Every participant/session must contain measured `exercise` and `recovery` rows, with recovery starting after the recorded exercise phase ends.

The proposed filter defines recovery onset as the first row marked `recovery`, then compares its measured bpm with the closest observation from 55–65 seconds later. If no reading falls in that window, the session is retained in the report but excluded from the HRR60 summary. This is a proposed descriptive rule, not a medical threshold; instructor approval and dataset documentation are required before drawing conclusions. The pipeline reports invalid and duplicate rows, does not impute values, and makes no diagnosis, health recommendation, or causal claim.

Uploads require the dataset source URL, reuse/license terms, and an uploader-reported description of the measurement and activity/recovery markers. The application does not independently verify those statements. Data, plots, downloads, and account-owned datasets require sign-in and are private to the uploading account.

## Tests

Run the focused Python tests:

```powershell
python -m unittest discover -s tests -v
```

The tests use explicitly labeled synthetic fixtures in temporary databases and files. They cover authentication, password hashing, CSRF, data ownership, recovery-window eligibility, invalid/duplicate records, plots, downloads, and the requirement for exercise/recovery markers.
