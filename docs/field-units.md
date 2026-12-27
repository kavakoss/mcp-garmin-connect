# Field units

Garmin's raw data mixes units, and some fields are named after a unit that Garmin does not use. For example, `recoveryTime` is in minutes, not hours ([issue #3](https://github.com/kavakoss/mcp-garmin-connect/issues/3)). The tables below are the contract for what this server returns. If you add a field, add its row.

## Conventions

- **Order:** `daily` lists are newest first. Index 0 is the most recent day.
- **Missing values** are `null`, never `0` or an estimate. A `0` is a value that Garmin reported.
- **Dates** are `YYYY-MM-DD`. Times are local time, without a time zone.
- **Errors:** an `errors` list names each Garmin endpoint that failed. The rest of the answer is still valid.

## Activity windows

`get_recent_activities` takes either a number of days or explicit dates:

```jsonc
{ "days": 30 }                                            // the last 30 days
{ "start_date": "2026-08-01", "end_date": "2026-08-31" }  // August 2026 only
```

Both dates are inclusive, and `end_date` defaults to today. Dates win over `days`. The answer then has a `window` with the dates that were used. A date in the wrong format, or a start after the end, gives an `error` instead of a list.

`limit` (default 50, at most 200) counts from your newest activity, not from the start of the window. A window that lies further back than your newest `limit` activities therefore comes back incomplete or empty. For older periods, set `limit` to 200. To reach past your newest 200 activities, raise [`GARMIN_MAX_ACTIVITY_LIMIT`](configuration.md#tool-limits) as well.

## Activities

| Field | Unit | Garmin's raw field | Conversion |
|---|---|---|---|
| `duration` | `"h:mm:ss"`, or `"m:ss"` below one hour | `duration` (seconds) | formatted |
| `duration_min`, `duration_seconds` | minutes, seconds | `duration` (seconds) | `/60` for minutes |
| `distance_km`, `total_km`, `total_distance_km` | kilometres | `distance` (metres) | `/1000` |
| `pace_min_km` | `"m:ss"` per km | `averageSpeed` (m/s) | derived |
| `pace`, `avg_pace`, `average_pace` | `"m:ss/km"` | distance and duration, or speed | derived |
| `pace_seconds_per_km` | seconds per km | `averageSpeed` (m/s) | derived |
| `hr_avg`, `hr_max`, `avg_hr`, `average_hr` | bpm | `averageHR`, `maxHR` | none |
| `cadence_spm`, `cadence`, `avg_cadence` | steps per minute for runs | `averageRunningCadenceInStepsPerMinute`, `averageRunCadence` | none |
| `avg_power_w`, `normalized_power_w` | watts | `avgPower`, `normPower` | none |
| `elevation_gain_m` | metres | `elevationGain` | none, assumed to be metres |
| `total_strokes` | count | `totalNumberOfStrokes` | none |
| `total_minutes`, `total_hours`, `total_duration_hours` | minutes, hours | `duration` (seconds) | derived |
| `training_effect.aerobic`, `training_effect.anaerobic` | Garmin's 0 to 5 scale | `trainingEffect`, `anaerobicTrainingEffect` | none |
| `hr_drift.drift_pct` | percent | computed from the laps | second half against first half |

## Sleep and recovery

| Field | Unit | Garmin's raw field | Conversion |
|---|---|---|---|
| `hours`, `avg_hours`, `weekly_avg_hours` | hours | `sleepTimeSeconds` | `/3600` |
| `score`, `avg_score`, `sleep_score` | 0 to 100 | `sleepScores.overall` | none |
| `bedtime_local`, `wake_time_local` | `"YYYY-MM-DDTHH:MM"`, local time | `sleepStartTimestampLocal`, `sleepEndTimestampLocal` | formatted |
| `deep_minutes`, `light_minutes`, `rem_minutes`, `awake_minutes` | minutes | `deepSleepSeconds`, `lightSleepSeconds`, `remSleepSeconds`, `awakeSleepSeconds` | `/60` |
| `last_night_avg_ms`, `weekly_avg_ms`, `hrv_weekly_avg`, `baseline_avg_ms`, `latest_ms` | milliseconds | `lastNightAvg`, `weeklyAvg`, `hrvWeeklyAverage` | baseline: average of the period |
| `bpm`, `latest_bpm`, `min_bpm`, `max_bpm`, `*_avg_bpm`, `resting_heart_rate_bpm` | bpm | `restingHeartRate` | none |
| `stress_avg`, `max_stress`, `period_avg_stress` | 0 to 100 | `avgStressLevel`, `maxStressLevel` | none |
| `rest_minutes`, `low_minutes`, `medium_minutes`, `high_minutes`, `activity_minutes` | minutes, `null` if Garmin did not supply them | `*StressDuration` (seconds) | `/60` |
| `charged`, `drained`, `highest`, `lowest`, `end_of_day` | Body Battery points | `charged`, `drained`, `highestBatteryLevel`, `lowestBatteryLevel`, `endOfDayBatteryLevel` | none |
| `recovery_time_hours` | **hours** | `recoveryTime` (**minutes**) | `/60` |

`recovery_time_hours` needs a watch and account with Training Readiness. A Forerunner 165, for example, has none, so the whole `training_readiness` object is `null`.

## Fitness and records

| Field | Unit | Garmin's raw field | Conversion |
|---|---|---|---|
| `vo2_max_running`, `vo2_max_cycling` | ml/kg/min | `vo2MaxPreciseValue` | rounded |
| `cycling_ftp_w` | watts | `functionalThresholdPower` | none |
| `race_predictions.*.seconds` | seconds | `time5K`, `time10K`, `timeHalfMarathon`, `timeMarathon` | none |
| `acute_load`, `chronic_load` | Garmin's training load, no unit | `acuteTrainingLoad`, `chronicTrainingLoad` | rounded |
| `load_ratio` | ratio of acute to chronic load | `acuteChronicWorkloadRatio` | rounded |
| `records[].value` | **mixed: read `value_unit`** | `value` | none |
| `records[].value_unit` | `duration`, `distance_m`, `elevation_m`, `watts`, `steps`, `days`, or `null` if unknown | derived from the label of the record | none |

## Body

These need the [Personal API](personal-api.md).

| Field | Unit | Garmin's raw field | Conversion |
|---|---|---|---|
| `weight_kg`, `avg_weight_kg`, `latest_weight_kg` | kilograms | `weight` (grams) | `/1000` |
| `bmi` | kg/m² | `bmi` | rounded |
| `body_fat_pct`, `body_water_pct` | percent | `bodyFat`, `bodyWater` | rounded |
| `body_muscle_kg` | kilograms | `muscleMass` (grams) | `/1000` |
| `avg_spo2`, `lowest_spo2`, `latest_spo2` | percent | `averageSpO2`, `lowestSpO2`, `latestSpO2` | rounded |
| `intake_ml`, `goal_ml` | millilitres | `valueInML`, `goalInML` | rounded |
| `steps`, `goal`, `avg_steps` | count | `totalSteps`, `stepGoal` | none |
| `fitness_age`, `chronological_age`, `achievable_fitness_age`, `previous_fitness_age` | years | `fitnessAge`, `chronologicalAge`, `achievableFitnessAge`, `previousFitnessAge` | none |
