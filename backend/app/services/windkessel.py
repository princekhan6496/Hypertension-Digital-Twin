"""Two-element Windkessel forward simulator (theoretical, user-parameterized).

Requires explicit resistance, compliance, stroke volume and heart rate. It is
not fitted to cuff BP and does not infer arterial properties from routine logs.
"""
from math import ceil

def simulate_windkessel(resistance: float, compliance: float, stroke_volume_ml: float, heart_rate_bpm: float, cycles: int = 8):
    if not (0.2 <= resistance <= 5.0): raise ValueError("Resistance must be 0.2–5.0 mmHg·s/mL")
    if not (0.2 <= compliance <= 3.0): raise ValueError("Compliance must be 0.2–3.0 mL/mmHg")
    if not (20 <= stroke_volume_ml <= 200): raise ValueError("Stroke volume must be 20–200 mL")
    if not (30 <= heart_rate_bpm <= 200): raise ValueError("Heart rate must be 30–200 bpm")
    period = 60.0 / heart_rate_bpm
    ejection = min(0.40 * period, 0.35)
    dt = 0.001
    steps = ceil(period * cycles / dt)
    pressure = 5.0
    values = []
    flow = stroke_volume_ml / ejection
    for i in range(steps):
        t = (i * dt) % period
        q_in = flow if t < ejection else 0.0
        pressure += ((q_in - pressure / resistance) / compliance) * dt
        if i >= steps - ceil(period / dt): values.append(pressure)
    tau = resistance * compliance
    # Downsample the final beat for a compact, plot-ready waveform.
    stride = max(1, len(values) // 40)
    waveform = [{"time_ms": round(i * dt * 1000, 1), "pressure_mmHg": round(values[i], 2)}
                for i in range(0, len(values), stride)]
    return {"status": "theoretical_simulation", "model": "two_element_windkessel",
            "inputs": {"resistance_mmHg_s_per_ml": resistance, "compliance_ml_per_mmHg": compliance,
                       "stroke_volume_ml": stroke_volume_ml, "heart_rate_bpm": heart_rate_bpm},
            "outputs": {"systolic_mmHg": round(max(values), 1), "diastolic_mmHg": round(min(values), 1),
                        "pulse_pressure_mmHg": round(max(values)-min(values), 1),
                        "time_constant_seconds": round(tau, 3),
                        "cardiac_output_l_min": round(stroke_volume_ml*heart_rate_bpm/1000, 2)},
            "waveform": waveform,
            "scope": "Forward mathematical simulation from supplied parameters only. Not patient-calibrated, not a diagnosis, and not an estimate of the user's arterial resistance or compliance."}
