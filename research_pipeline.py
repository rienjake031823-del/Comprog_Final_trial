"""Reproducible, upload-driven cleaning and summaries for the BIO-01 project."""

import csv
import math
from collections import defaultdict

import numpy as np


MAX_ROWS = 50_000
REQUIRED_COLUMNS = {
    "participant_id",
    "session_id",
    "time_seconds",
    "heart_rate_bpm",
    "activity_phase",
}
PHASES = {"exercise", "recovery", "rest"}


class DatasetError(ValueError):
    """Raised when an uploaded CSV cannot support the documented pipeline."""


def _number(value):
    if value is None or not value.strip():
        return None
    try:
        number = float(value)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def clean_csv(path):
    """Validate measurements, remove invalid/duplicate rows, and derive recovery time."""
    retained = []
    seen = set()
    invalid_rows = 0
    duplicate_rows = 0
    input_rows = 0

    try:
        with open(path, "r", encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source)
            if not reader.fieldnames:
                raise DatasetError("The CSV is empty or has no header row.")
            reader.fieldnames = [name.strip().casefold() for name in reader.fieldnames]
            if len(set(reader.fieldnames)) != len(reader.fieldnames):
                raise DatasetError("Column names must be unique after normalization.")
            missing = REQUIRED_COLUMNS - set(reader.fieldnames)
            if missing:
                expected = ", ".join(sorted(REQUIRED_COLUMNS))
                raise DatasetError(f"Missing required columns. Required: {expected}.")

            for raw in reader:
                input_rows += 1
                if input_rows > MAX_ROWS:
                    raise DatasetError(f"CSV files are limited to {MAX_ROWS:,} data rows.")
                row = {key: (value or "").strip() for key, value in raw.items() if key}
                participant_id = row.get("participant_id", "")
                session_id = row.get("session_id", "")
                time_seconds = _number(row.get("time_seconds"))
                heart_rate = _number(row.get("heart_rate_bpm"))
                phase = row.get("activity_phase", "").casefold()
                if (
                    not participant_id
                    or not session_id
                    or time_seconds is None
                    or time_seconds < 0
                    or heart_rate is None
                    or not 20 <= heart_rate <= 250
                    or phase not in PHASES
                ):
                    invalid_rows += 1
                    continue

                key = (participant_id.casefold(), session_id.casefold(), time_seconds)
                if key in seen:
                    duplicate_rows += 1
                    continue
                seen.add(key)
                retained.append(
                    {
                        "participant_id": participant_id,
                        "session_id": session_id,
                        "time_seconds": time_seconds,
                        "heart_rate_bpm": heart_rate,
                        "activity_phase": phase,
                    }
                )
    except UnicodeDecodeError as error:
        raise DatasetError("Upload a UTF-8 encoded CSV file.") from error
    except csv.Error as error:
        raise DatasetError(f"Could not parse the CSV: {error}") from error

    if not retained:
        raise DatasetError("No valid heart-rate observations remain after cleaning.")

    sessions = defaultdict(list)
    for row in retained:
        sessions[(row["participant_id"].casefold(), row["session_id"].casefold())].append(row)

    for session_rows in sessions.values():
        phases = {row["activity_phase"] for row in session_rows}
        if "exercise" not in phases or "recovery" not in phases:
            raise DatasetError(
                "Each participant/session needs measured exercise and recovery rows."
            )
        recovery_start = min(
            row["time_seconds"]
            for row in session_rows
            if row["activity_phase"] == "recovery"
        )
        exercise_end = max(
            row["time_seconds"]
            for row in session_rows
            if row["activity_phase"] == "exercise"
        )
        if recovery_start <= exercise_end:
            raise DatasetError(
                "Recovery must begin after the recorded exercise phase ends."
            )
        for row in session_rows:
            if row["activity_phase"] == "recovery":
                row["recovery_elapsed_seconds"] = row["time_seconds"] - recovery_start

    retained.sort(
        key=lambda row: (
            row["participant_id"].casefold(),
            row["session_id"].casefold(),
            row["time_seconds"],
        )
    )
    return retained, {
        "input_rows": input_rows,
        "retained_rows": len(retained),
        "invalid_rows": invalid_rows,
        "duplicate_rows": duplicate_rows,
        "columns": reader.fieldnames,
        "session_count": len(sessions),
        "participant_count": len({key[0] for key in sessions}),
    }


def session_recovery_metrics(rows):
    """Return one observed start-to-60-second comparison per eligible session."""
    sessions = defaultdict(list)
    for row in rows:
        key = (row["participant_id"].casefold(), row["session_id"].casefold())
        sessions[key].append(row)

    results = []
    for key, session_rows in sessions.items():
        recovery_rows = [
            row for row in session_rows if row["activity_phase"] == "recovery"
        ]
        if not recovery_rows:
            continue
        start = min(row["recovery_elapsed_seconds"] for row in recovery_rows)
        start_row = min(
            recovery_rows,
            key=lambda row: abs(row["recovery_elapsed_seconds"] - start),
        )
        near_60 = [
            row
            for row in recovery_rows
            if abs(row["recovery_elapsed_seconds"] - 60) <= 5
        ]
        metric = {
            "participant_id": session_rows[0]["participant_id"],
            "session_id": session_rows[0]["session_id"],
            "recovery_start_hr_bpm": start_row["heart_rate_bpm"],
            "hr_at_60_seconds_bpm": None,
            "hrr60_bpm": None,
        }
        if near_60:
            at_60 = min(
                near_60,
                key=lambda row: abs(row["recovery_elapsed_seconds"] - 60),
            )
            metric["hr_at_60_seconds_bpm"] = at_60["heart_rate_bpm"]
            metric["hrr60_bpm"] = round(
                start_row["heart_rate_bpm"] - at_60["heart_rate_bpm"], 6
            )
        results.append(metric)
    return results


def summarize(rows):
    if not rows:
        return None
    phase_summary = {}
    for phase in ("exercise", "recovery", "rest"):
        values = np.asarray(
            [
                row["heart_rate_bpm"]
                for row in rows
                if row["activity_phase"] == phase
                and (
                    phase != "recovery"
                    or row.get("recovery_elapsed_seconds", 0) <= 60
                )
            ],
            dtype=float,
        )
        if values.size:
            phase_summary[phase] = {
                "count": int(values.size),
                "mean": round(float(np.mean(values)), 6),
                "median": round(float(np.median(values)), 6),
                "std_dev": round(float(np.std(values, ddof=1)) if values.size > 1 else 0.0, 6),
            }

    metrics = session_recovery_metrics(rows)
    eligible = [item["hrr60_bpm"] for item in metrics if item["hrr60_bpm"] is not None]
    return {
        "observation_count": len(rows),
        "participant_count": len({row["participant_id"].casefold() for row in rows}),
        "session_count": len(metrics),
        "hrr60_eligible_sessions": len(eligible),
        "hrr60_missing_sessions": len(metrics) - len(eligible),
        "mean_hrr60_bpm": round(float(np.mean(eligible)), 6) if eligible else None,
        "median_hrr60_bpm": round(float(np.median(eligible)), 6) if eligible else None,
        "phase_summary": phase_summary,
        "session_metrics": metrics,
    }


def filter_rows(rows, participant_id=""):
    if participant_id and participant_id not in {
        row["participant_id"] for row in rows
    }:
        raise DatasetError("Unknown participant filter.")
    return [
        row
        for row in rows
        if not participant_id or row["participant_id"] == participant_id
    ]
