"""Transparent longitudinal analytics. Outputs are monitoring estimates, not diagnoses."""
from __future__ import annotations
from datetime import datetime, timedelta, timezone
from statistics import median, mean, pstdev
from math import sqrt


def robust_forecast(rows, value_key: str, date_key: str, horizons=(7, 14, 30), min_points=14, min_span_days=14):
    points=[]
    for row in rows:
        dt=row[date_key]
        if isinstance(dt,str): dt=datetime.fromisoformat(dt.replace('Z','+00:00'))
        points.append(((dt - rows[0][date_key]).total_seconds()/86400 if isinstance(rows[0][date_key],datetime) else (dt-datetime.fromisoformat(rows[0][date_key].replace('Z','+00:00'))).total_seconds()/86400, float(row[value_key])))
    points.sort(key=lambda x:x[0])
    if len(points)<min_points or points[-1][0]-points[0][0]<min_span_days:
        return {"status":"insufficient_data","observations":len(points),"minimum_observations":min_points,"minimum_span_days":min_span_days,"forecasts":[],"reason":f"Need at least {min_points} observations spanning {min_span_days} days."}
    slopes=[]
    for i in range(len(points)):
        for j in range(i+1,len(points)):
            dx=points[j][0]-points[i][0]
            if dx>0: slopes.append((points[j][1]-points[i][1])/dx)
    slope=median(slopes) if slopes else 0.0
    intercept=median([y-slope*x for x,y in points])
    residuals=[y-(intercept+slope*x) for x,y in points]
    sigma=max(pstdev(residuals),0.5)
    last_x,last_y=points[-1]
    forecasts=[]
    for day in horizons:
        estimate=intercept+slope*(last_x+day)
        # Wider uncertainty with horizon; deliberately not a clinical prediction interval.
        spread=1.96*sigma*sqrt(1+day/max(1,points[-1][0]-points[0][0]))
        forecasts.append({"day":day,"estimate":round(estimate,1),"lower":round(estimate-spread,1),"upper":round(estimate+spread,1)})
    # Walk-forward one-step backtest; fit only on prior observations.
    errors=[]
    for idx in range(max(7,len(points)//2),len(points)):
        train=points[:idx]
        if len(train)<5: continue
        s=[]
        for i in range(len(train)):
            for j in range(i+1,len(train)):
                dx=train[j][0]-train[i][0]
                if dx>0:s.append((train[j][1]-train[i][1])/dx)
        sl=median(s) if s else 0
        it=median([y-sl*x for x,y in train])
        pred=it+sl*points[idx][0]
        errors.append(points[idx][1]-pred)
    mae=mean([abs(e) for e in errors]) if errors else None
    rmse=sqrt(mean([e*e for e in errors])) if errors else None
    return {"status":"trend_projection_available","observations":len(points),"span_days":round(points[-1][0]-points[0][0],1),"last_value":last_y,"daily_trend":round(slope,3),"forecasts":forecasts,"uncertainty_note":"Exploratory robust trend extrapolation with residual-based bands; not a validated clinical forecast and not suitable for treatment decisions.","backtest":{"method":"expanding-window one-step-ahead trend baseline","n_predictions":len(errors),"mae":round(mae,2) if mae is not None else None,"rmse":round(rmse,2) if rmse is not None else None,"status":"internal historical backtest only; not external or clinical validation"}}


def build_prevention_insights(patient, bp_rows, weight_rows, food_rows, activity_rows, sleep_rows, stress_rows):
    diagnosed=bool(patient.diagnosis_hypertension)
    bp7=[x for x in bp_rows if x.measured_at >= datetime.now(timezone.utc).replace(tzinfo=None)-timedelta(days=7)]
    avg_sys=round(mean([x.systolic for x in bp7]),1) if bp7 else None
    avg_dia=round(mean([x.diastolic for x in bp7]),1) if bp7 else None
    sodium_by_day={}
    for item in food_rows:
        day=item.logged_at.date().isoformat()
        sodium_by_day[day]=sodium_by_day.get(day,0.0)+float(item.sodium_mg or 0)
    sodium_daily_avg=mean(sodium_by_day.values()) if sodium_by_day else None
    sleep_avg=round(mean([x.hours for x in sleep_rows]),1) if sleep_rows else None
    activity_week=sum(x.minutes for x in activity_rows if x.logged_at >= datetime.now(timezone.utc).replace(tzinfo=None)-timedelta(days=7))
    bmi=None
    if weight_rows and patient.height_cm:
        bmi=round(weight_rows[-1].weight_kg/((patient.height_cm/100)**2),1)
    factors=[]; actions=[]
    if avg_sys is None: factors.append({"factor":"Blood pressure baseline","status":"missing","detail":"No recent BP series to characterize your baseline."})
    elif avg_sys>=130 or (avg_dia is not None and avg_dia>=80):
        factors.append({"factor":"Recent BP average","status":"review","detail":f"7-day logged average: {avg_sys}/{avg_dia} mmHg. Confirm technique and review repeated readings with a clinician."})
        actions.append("Record BP consistently after seated rest, using a validated upper-arm monitor and the same measurement routine.")
    else:factors.append({"factor":"Recent BP average","status":"observed","detail":f"7-day logged average: {avg_sys}/{avg_dia} mmHg; this does not rule out hypertension."})
    if bmi is None:factors.append({"factor":"Weight/BMI","status":"missing","detail":"Height and recent weight are needed for BMI context."})
    else:
        factors.append({"factor":"Weight/BMI","status":"review" if bmi>=25 else "observed","detail":f"BMI {bmi}; BMI is a screening measure and should be interpreted in context."})
        if bmi>=25:actions.append("Discuss a sustainable weight and waist-circumference plan with a qualified clinician or dietitian.")
    if not food_rows:factors.append({"factor":"Dietary sodium","status":"missing","detail":"Food diary is too sparse to estimate sodium exposure."})
    else:
        factors.append({"factor":"Logged sodium","status":"review" if sodium_daily_avg is not None and sodium_daily_avg>2000 else "observed","detail":f"Average {round(sodium_daily_avg)} mg per food-logged day across {len(sodium_by_day)} days; partial diaries underestimate intake and are not a full-day estimate."})
        actions.append("Track added salt and high-sodium packaged foods, pickles, papad, namkeen and sauces. ICMR-NIN 2024 advises limiting salt to about 5 g/day (about 2,000 mg sodium).")
    if sleep_avg is None:factors.append({"factor":"Sleep","status":"missing","detail":"Log sleep duration consistently."})
    else:
        factors.append({"factor":"Sleep","status":"review" if sleep_avg<7 else "observed","detail":f"Logged average {sleep_avg} hours for available records."})
        if sleep_avg<7:actions.append("Review sleep duration, regularity and possible sleep-apnoea symptoms with a clinician.")
    if activity_week==0:factors.append({"factor":"Physical activity","status":"missing","detail":"No activity minutes logged in the last seven days."})
    else:factors.append({"factor":"Physical activity","status":"observed","detail":f"{activity_week} minutes logged in the last seven days."})
    if stress_rows:factors.append({"factor":"Stress","status":"observed","detail":f"Most recent self-reported stress level: {stress_rows[0].level}/10."})
    else:factors.append({"factor":"Stress","status":"missing","detail":"No stress observations recorded."})
    actions += ["Build toward regular moderate physical activity, increasing gradually according to your health and clinician advice.","Avoid tobacco and limit alcohol; discuss persistent stress and sleep problems with a health professional."]
    if patient.kidney_disease or patient.potassium_restricted:
        actions.append("Potassium advice is intentionally withheld because kidney disease or a potassium restriction is recorded; obtain individualized renal-dietitian guidance.")
    else:
        actions.append("Prefer varied vegetables, fruits, pulses and minimally processed foods; do not start potassium supplements or potassium-based salt substitutes without clinician advice.")
    return {"pathway":"management" if diagnosed else "prevention","diagnosed_hypertension":diagnosed,"risk_score":None,"risk_score_status":"not_calculated","explanation":"No validated, India-population-calibrated incident-hypertension model and complete risk-factor dataset is configured. This is a modifiable-factor review, not a probability or diagnosis.","factors":factors,"actions":actions,"bp_7day_average":{"systolic":avg_sys,"diastolic":avg_dia,"n":len(bp7)},"data_completeness":{"bp_readings_7d":len(bp7),"food_logs_available":len(food_rows),"food_logged_days":len(sodium_by_day),"activity_logs_7d":activity_week,"sleep_logs_available":len(sleep_rows)}}
