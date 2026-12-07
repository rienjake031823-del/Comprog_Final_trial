# BIO-01 Research Proposal and Data Verification Record

**Working title:** *Descriptive Heart Rate Recovery After Recorded Exercise*

**Researcher:** Riel Jake Castillo · TUPM-26-7929

**Course:** Computer Programming 1 · Activity 10

**Section:** Same as Wendel Antaran; the exact section identifier was not present in the available project materials.
**Status:** Proposal and software protocol only. No study dataset has been submitted, instructor verification is pending, and there are no empirical results.

## Topic and research question

**Topic ID:** `BIO-01`. Student-number final digit `9` maps to Biomedical and Wearable Systems (BIO); surname initial `C` maps to concept `01`.

**Question:** In an instructor-approved dataset with measured heart rate and documented activity/recovery markers, how does heart rate change from the first recorded recovery observation to the nearest measurement 55–65 seconds after recovery begins?

This is a descriptive within-session comparison. It is not a diagnosis, a fitness or safety threshold, an intervention effect, or evidence that one group is healthier than another. A generic ECG trace without a defensible heart-rate series and documented recovery event does not meet the question's data requirements.

## Objectives

1. Select an ethically and legally usable, instructor-approved dataset that includes measured heart rate in bpm, participant/session identifiers, elapsed time, and documented exercise/recovery markers.
2. Record the source, license or access conditions, measurement provenance, activity protocol, missingness, and any unit or time conversions before analysis.
3. Clean the data reproducibly and report invalid, duplicate, retained, and HRR60-ineligible session counts without imputing measurements.
4. Describe observed recovery trajectories and session-level differences while stating sensor, protocol, sampling, participant, and missing-data limitations.
5. Complete an IEEE-style report only after the actual source and analysis have been verified; do not fill its results or conclusions with invented values.

## Dataset screening and verification

**No dataset has been selected or approved.** The following record was screened as a possible source, not downloaded or used:

| Candidate source | Documented information | Suitability and verification |
|---|---|---|
| [UCI Machine Learning Repository: PAMAP2 Physical Activity Monitoring](https://archive.ics.uci.edu/dataset/231/pamap2+physical+activity+monitoring) | The repository describes recordings from nine participants wearing a heart-rate monitor and activity sensors; time-stamped rows include activity labels and heart rate in bpm. Its listed license is CC BY 4.0. | **Not currently suitable for this recovery question.** The repository description documents activity labels, but does not establish a protocol-defined recovery interval after exercise. Do not treat the `other/transient` activity label as recovery without source documentation and instructor approval. The exact files, label behavior, missing values, license attribution requirements, and instructor acceptability still need verification. |

The UCI record is a credible candidate to investigate, but its documented metadata do not establish the core recovery-event requirement. No compatible source with documented recovery timing has been confirmed yet. The student and instructor must confirm a specific record before upload or empirical interpretation. The uploader-entered URL, terms, and marker method are unverified statements; this app does not fetch, validate, or certify them.

### Approval checklist

- [ ] Instructor approval for the exact provider record, dataset version, and research question.
- [ ] Instructor confirmation that the selected records contain measured HR values and explicit recovery event timing.
- [ ] Verify consent/ethics and permitted access, reuse, redistribution, and attribution terms.
- [ ] Verify participant/session identity, time base, sampling cadence, bpm units, sensor provenance, and all phase-label meanings.
- [ ] Define how exercise ends and recovery starts; verify those markers against the source protocol.
- [ ] Approve the 55–65 second matching window and first-recorded-recovery baseline before examining outcome summaries.
- [ ] Record the source-file version, download date, exclusions, missingness, and any transformations.
- [ ] Obtain and review the original assignment handout and confirm its required section label and paper specifications.

## Upload schema

The Flask application accepts UTF-8 CSVs up to 10 MB and 50,000 rows. Required columns:

| Column | Meaning and rule |
|---|---|
| `participant_id` | Non-empty participant identifier; do not include direct identifiers unless explicitly approved and necessary. |
| `session_id` | Non-empty, participant-scoped recording-session identifier. |
| `time_seconds` | Finite non-negative elapsed seconds on the same session clock. |
| `heart_rate_bpm` | Finite measured beats per minute from 20 through 250. The range is an input-quality guard, not a medical assessment range. |
| `activity_phase` | `exercise`, `recovery`, or `rest`, with meanings supported by the source protocol. Each session must contain at least one exercise and one recovery row, and recovery must start after the recorded exercise phase ends. |

Example header:

```csv
participant_id,session_id,time_seconds,heart_rate_bpm,activity_phase
```

No example measurements are included with the project. Test-only synthetic rows are not research observations.

## Pre-specified filter and outcome definition

The proposed filter retains all valid rows for all participants or one selected participant. For each participant/session, recovery onset is the earliest time marked `recovery`. The baseline is the measured heart rate at that first recovery row. The 60-second comparison is the closest measured heart rate from 55 through 65 seconds after recovery onset. Define:

`HRR60 (bpm) = recovery-onset heart rate (bpm) − selected near-60-second heart rate (bpm)`

If there is no measurement in the 55–65 second window, the session remains in cleaning/coverage counts but is excluded from HRR60 summaries. No interpolation, extrapolation, imputation, physiologic threshold, or causal test is applied. This rule must be confirmed with the instructor and actual dataset protocol before final analysis.

## Reproducible processing and planned summaries

The pipeline normalizes header case and surrounding whitespace; requires the five schema columns; accepts only the three documented phase labels; drops rows with blank identifiers, invalid/negative elapsed time, non-finite/out-of-range heart rate, or unknown phase; retains the first case-insensitive participant/session/time duplicate; sorts records by participant, session, and elapsed time; and requires both exercise and recovery observations per session, with recovery starting after the last recorded exercise row. Recovery elapsed time is derived from the first recovery-marked observation. It reports input, retained, invalid, and duplicate counts, plus participant/session counts. It does not impute values.

For the selected participant subset, the application reports the number of sessions with and without a near-60-second measurement, mean/median HRR60 when eligible data exist, and counts/mean/median/sample standard deviation for exercise and the first 60 seconds of recovery. It renders three static views from uploaded measurements: recovery heart-rate traces, an HRR60 distribution, and mean bpm for exercise versus early recovery. It also provides two user-controlled data-playback animations: measured recovery traces over elapsed seconds and per-session observed HRR60 differences. Neither animation simulates or generates physiological measurements.

These are exploratory descriptive summaries. Interpret approved results in light of sensor validity, activity protocol, sampling cadence, selection, missingness, participant variability, and uncertainty. Do not claim a clinical meaning or causal effect.

## Expected deliverables and current limits

The app implements account registration/sign-in/sign-out, CSRF-protected forms, private per-account uploads, a deterministic cleaning and summary pipeline, selected-subset downloads, three static plots, two controllable measurement-based animations, and this verification proposal.

No data have been approved or uploaded. There is therefore no sample size, observed effect, statistical significance, conclusion, or completed empirical IEEE paper. The draft at `static/docs/IEEE_PAPER_DRAFT.md` is an outline with explicit pending sections only. Complete it only after dataset and protocol approval, and cite the exact source and version actually analyzed.

## References

- Reiss, A. (2012). “PAMAP2 Physical Activity Monitoring.” UCI Machine Learning Repository. [https://doi.org/10.24432/C5NW2H](https://doi.org/10.24432/C5NW2H). Repository description and license reviewed 2026-12-07; data not downloaded or analyzed.
- Creative Commons. “Attribution 4.0 International (CC BY 4.0).” [https://creativecommons.org/licenses/by/4.0/](https://creativecommons.org/licenses/by/4.0/). Verify the selected dataset's current terms and attribution before use.
