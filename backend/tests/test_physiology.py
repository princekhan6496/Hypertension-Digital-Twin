from datetime import datetime, timedelta
from app.services.physiology import build_hemodynamic_state

class Reading:
    def __init__(self, systolic, diastolic, pulse, measured_at):
        self.systolic=systolic; self.diastolic=diastolic; self.pulse=pulse; self.measured_at=measured_at

def test_hemodynamic_state_calculates_map_and_pulse_pressure():
    rows=[Reading(140, 90, 75, datetime(2026, 1, 1)+timedelta(days=i)) for i in range(3)]
    result=build_hemodynamic_state(rows)
    assert result['status']=='available'
    assert result['latest']['pulse_pressure']==50.0
    assert result['latest']['mean_arterial_pressure']==round(90+50/3,1)
    assert result['latest']['rate_pressure_product']==result['latest']['systolic_filtered']*75

def test_empty_hemodynamic_state():
    assert build_hemodynamic_state([])['status']=='insufficient_data'


def test_rpp_never_pairs_latest_bp_with_older_pulse():
    rows=[Reading(130, 80, 72, datetime(2026, 1, 1)), Reading(145, 90, None, datetime(2026, 1, 2))]
    result=build_hemodynamic_state(rows)
    assert result["latest"]["rate_pressure_product"] is None
    assert result["latest"]["rate_pressure_product_basis"].startswith("pulse_missing")


def test_rpp_never_pairs_latest_bp_with_older_pulse():
    rows=[Reading(130, 80, 72, datetime(2026, 1, 1)), Reading(145, 90, None, datetime(2026, 1, 2))]
    result=build_hemodynamic_state(rows)
    assert result["latest"]["rate_pressure_product"] is None
    assert result["latest"]["rate_pressure_product_basis"].startswith("pulse_missing")
