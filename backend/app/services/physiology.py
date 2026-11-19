"""Lightweight hemodynamic state estimates from cuff BP observations.

This is not a full Windkessel model: cuff BP (and optional pulse) cannot identify
arterial resistance/compliance or reconstruct a pressure waveform.
"""
from __future__ import annotations
from math import isfinite
from statistics import mean


def _kalman_1d(values, process_noise=1.5, measurement_noise=9.0):
    state = None
    variance = 1.0
    out = []
    for raw in values:
        z = float(raw)
        if not isfinite(z):
            out.append(state)
            continue
        if state is None:
            state, variance = z, measurement_noise
        else:
            variance += process_noise
            gain = variance / (variance + measurement_noise)
            state += gain * (z - state)
            variance *= (1.0 - gain)
        out.append(round(state, 1))
    return out


def build_hemodynamic_state(bp_rows):
    rows = sorted(bp_rows, key=lambda x: x.measured_at)
    if not rows:
        return {"status": "insufficient_data", "message": "Add blood-pressure readings to estimate hemodynamic trends.", "series": [], "latest": None}
    sys_s = _kalman_1d([x.systolic for x in rows])
    dia_s = _kalman_1d([x.diastolic for x in rows])
    series = []
    for row, s, d in zip(rows, sys_s, dia_s):
        pp = max(0.0, s-d)
        series.append({"measured_at": row.measured_at.isoformat(), "systolic_filtered": s,
                       "diastolic_filtered": d, "pulse_pressure": round(pp, 1),
                       "mean_arterial_pressure": round(d + pp/3.0, 1),
                       "pulse": row.pulse})
    latest = series[-1]
    # RPP must use pulse recorded with the same latest cuff observation.
    # Never pair the latest SBP with an older pulse from another measurement.
    latest_pulse = rows[-1].pulse
    valid_pulse = latest_pulse is not None and 35 <= latest_pulse <= 220
    latest["rate_pressure_product"] = round(latest["systolic_filtered"] * latest_pulse) if valid_pulse else None
    latest["rate_pressure_product_basis"] = "latest_reading_paired_pulse" if valid_pulse else "pulse_missing_or_out_of_range_for_latest_reading"
    return {"status": "available", "method": "1D Kalman smoothing of cuff systolic and diastolic readings",
            "latest": latest, "series": series,
            "summary": {"mean_arterial_pressure": round(mean(x["mean_arterial_pressure"] for x in series), 1),
                        "pulse_pressure": round(mean(x["pulse_pressure"] for x in series), 1)},
            "model_scope": "Hemodynamic indices and smoothed cuff readings only; not a full Windkessel model or arterial-compliance measurement."}
