"""Simulated cube register of a G+22 tower (CLAUDE.md s.6). Nothing here is real site data.

Order of work: schedule -> pours -> trucks -> samples -> planted problems ->
cubes, keeping only tests dated up to the as-of date. All randomness comes from
one generator seeded with config.SEED.
"""
import math
from datetime import date, datetime, time, timedelta

import numpy as np
import pandas as pd

import config
from src import build_db, rules

SITE_TABLES = ["suppliers", "mixes", "pours", "deliveries", "samples", "cubes"]


def _working_day(d):
    return d + timedelta(days=1) if d.weekday() == 6 else d


def _column_grade(floor):
    low, mid = config.ELEMENT_GRADES["column_floors_B1_7"], config.ELEMENT_GRADES["column_floors_8_15"]
    return low if floor <= 7 else mid if floor <= 15 else config.ELEMENT_GRADES["column_floors_16_22"]


def _schedule(rng):
    """(cast date, floor, element, grade, volume) for every pour, in date order."""
    def volume(element):
        low, high = config.POUR_VOLUME_M3[element]
        return int(rng.integers(low, high + 1))

    def add(day, floor, element, grade, vol=None):
        out.append((_working_day(day), floor, element, grade, vol or volume(element)))
        return out[-1][0]

    out = []
    day = config.START_DATE
    for _ in range(config.RAFT_POURS):
        day = add(day, config.RAFT_FLOOR, "raft", config.ELEMENT_GRADES["raft"])
        day += timedelta(days=config.RAFT_GAP_DAYS)
    for i in range(config.BASEMENT_WALL_POURS):
        vol = config.UNDER_SAMPLED_VOLUME_M3 if i == 1 else None
        day = add(day, config.BASEMENT_FLOOR, "basement_wall",
                  config.ELEMENT_GRADES["basement_wall"], vol)
        day += timedelta(days=config.FLOOR_CYCLE_DAYS // 2)

    previous_slab = day
    for floor in range(config.BASEMENT_FLOOR, config.TOP_FLOOR + 1):
        lead = int(rng.integers(config.COLUMN_LEAD_DAYS[0], config.COLUMN_LEAD_DAYS[1] + 1))
        columns = add(previous_slab + timedelta(days=config.FLOOR_CYCLE_DAYS - lead),
                      floor, "column_wall", _column_grade(floor))
        slab = columns + timedelta(days=lead)
        if slab.month in config.MONSOON_MONTHS:
            slab += timedelta(days=int(rng.integers(0, config.MONSOON_MAX_SLIP_DAYS + 1)))
        previous_slab = add(slab, floor, "slab_beam", config.ELEMENT_GRADES["slab_beam"])
    return sorted(out, key=lambda p: p[0])


def _dimensions():
    suppliers = [(s, f"RMC Plant {s} (simulated)", f"Simulated location {s}", spec["sd_factor"])
                 for s, spec in config.SUPPLIERS.items()]
    mixes = []
    for fck in sorted(set(config.ELEMENT_GRADES.values())):
        sd = rules.assumed_sd(fck)
        mixes.append((f"M{fck}", f"M{fck}", fck, sd, rules.target_mean(fck, sd),
                      config.SLUMP_MIN_MM, config.SLUMP_MAX_MM, config.MAX_WC_RATIO[config.EXPOSURE]))
    return (pd.DataFrame(suppliers, columns=["supplier_id", "name", "plant_location", "sd_factor"]),
            pd.DataFrame(mixes, columns=["mix_id", "grade", "fck_mpa", "assumed_sd_mpa",
                                         "target_mean_mpa", "slump_min_mm", "slump_max_mm",
                                         "max_wc_ratio"]))


def _allot_suppliers(rng, count):
    """Shuffled blocks: independent draws are too uneven for this few pours."""
    block = [name for name, spec in config.SUPPLIERS.items()
             for _ in range(round(spec["share"] * config.SUPPLIER_BLOCK))]
    out = []
    while len(out) < count:
        out += [str(s) for s in rng.permutation(block)]
    return out[:count]


def _pours(rng):
    planned = _schedule(rng)
    suppliers = _allot_suppliers(rng, len(planned))
    rows = [{"pour_id": f"P{i:04d}", "cast_date": d.isoformat(), "floor": floor, "element": element,
             "mix_id": f"M{grade}", "supplier_id": suppliers[i - 1],
             "volume_m3": vol, "is_simulated": 1}
            for i, (d, floor, element, grade, vol) in enumerate(planned, 1)]
    return pd.DataFrame(rows)


def _trucks(rng, pours):
    """A truck outside the slump range is turned away and another one is sent."""
    mid = (config.SLUMP_MIN_MM + config.SLUMP_MAX_MM) / 2
    rows = []
    for pour in pours.itertuples():
        clock = datetime.combine(date.fromisoformat(pour.cast_date), time(config.FIRST_TRUCK_HOUR))
        remaining = float(pour.volume_m3)
        while remaining > 0:
            step = config.SLUMP_ROUND_MM
            slump = int(round(rng.normal(mid, config.SLUMP_SD_MM) / step) * step)
            placed = int(config.SLUMP_MIN_MM <= slump <= config.SLUMP_MAX_MM)
            load = min(config.TRUCK_VOLUME_M3, remaining)
            rows.append({"truck_id": f"T{len(rows) + 1:05d}", "pour_id": pour.pour_id,
                         "arrival_time": clock.strftime("%Y-%m-%dT%H:%M"),
                         "volume_m3": load, "slump_mm": slump, "placed": placed})
            remaining -= load * placed
            clock += timedelta(minutes=config.TRUCK_INTERVAL_MIN)
    return pd.DataFrame(rows)


def _first_pour(pours, element, floor):
    """The planted problems avoid the drifting supplier, so that each stands alone."""
    hit = pours[(pours["element"] == element) & (pours["floor"] >= floor)
                & (pours["supplier_id"] != config.DRIFT_SUPPLIER)]
    return hit.sort_values(["floor", "pour_id"]).iloc[0]["pour_id"]


def _samples(rng, pours, trucks, under_sampled):
    rows = []
    for pour in pours.itertuples():
        need = rules.required_samples(pour.volume_m3) - (pour.pour_id == under_sampled)
        placed = trucks[(trucks["pour_id"] == pour.pour_id) & (trucks["placed"] == 1)]["truck_id"]
        for no, truck in enumerate(sorted(rng.choice(placed.to_numpy(), size=need, replace=False)), 1):
            rows.append({"sample_id": f"S{len(rows) + 1:05d}", "pour_id": pour.pour_id,
                         "truck_id": str(truck), "sample_no": no})
    return pd.DataFrame(rows)


def _strengths(rng, pours, mixes, samples, shifts):
    """Batch strength and cube values per sample, before planted changes and the date cut."""
    info = samples.merge(pours, on="pour_id").merge(mixes, on="mix_id")
    drift_from = date.fromisoformat(
        pours[pours["floor"] >= config.DRIFT_START_FLOOR]["cast_date"].min())
    batch = {}
    for row in info.itertuples():
        spec = config.SUPPLIERS[row.supplier_id]
        mean = row.target_mean_mpa + spec["bias_mpa"]
        if shifts and row.supplier_id == config.DRIFT_SUPPLIER:
            elapsed = (date.fromisoformat(row.cast_date) - drift_from).days
            share = min(max(elapsed / config.DRIFT_DAYS, 0.0), 1.0)
            mean -= config.DRIFT_SIZE_SD * row.assumed_sd_mpa * share
        mu = rng.normal(mean, row.assumed_sd_mpa * spec["sd_factor"])
        r7 = rng.normal(config.R7_MEDIAN, config.R7_SIM_SD)
        noise = rng.normal(0, config.CUBE_NOISE_SD, size=(2, config.CUBES_PER_SAMPLE))
        batch[row.sample_id] = {"mu": mu, "r7": r7, "noise7": noise[0], "noise28": noise[1]}
    return batch, info, drift_from


def _cube_values(b):
    return {config.EARLY_AGE_DAYS: [round(float(b["mu"] * b["r7"] * (1 + e)), 1) for e in b["noise7"]],
            config.ACCEPT_AGE_DAYS: [round(float(b["mu"] * (1 + e)), 1) for e in b["noise28"]]}


def _plant(batch, info, pours, trucks, drift_from, shifts):
    """Change the data for each planted problem and return the answer key."""
    info = info.merge(trucks[["truck_id", "arrival_time"]], on="truck_id")
    first_sample = lambda pour_id: info[info["pour_id"] == pour_id].sort_values("sample_id").iloc[0]
    key = []

    def record(kind, pour_id="", truck_id="", sample_id="", flag=""):
        key.append({"issue_id": f"I{len(key) + 1}", "type": kind, "pour_id": pour_id,
                    "truck_id": truck_id, "sample_id": sample_id, "expected_flag": flag})

    drifting = pours[(pours["supplier_id"] == config.DRIFT_SUPPLIER)
                     & (pours["cast_date"] >= drift_from.isoformat())]
    record("SUPPLIER_DRIFT", ";".join(drifting["pour_id"]),
           flag=f"CUSUM signal for supplier {config.DRIFT_SUPPLIER}")

    bad = first_sample(_first_pour(pours, "column_wall", config.BAD_BATCH_FLOOR))
    if shifts:
        batch[bad.sample_id].update(mu=bad.fck_mpa - config.BAD_BATCH_BELOW_FCK_MPA, r7=config.R7_P10)
    record("BAD_BATCH", bad.pour_id, bad.truck_id, bad.sample_id,
           "EARLY_WARNING_7D then INDIVIDUAL_FAIL (INVESTIGATE)")

    slab = _first_pour(pours, "slab_beam", config.BAD_SLUMP_FLOOR)
    truck = trucks[(trucks["pour_id"] == slab) & (trucks["placed"] == 1)].iloc[0]["truck_id"]
    trucks.loc[trucks["truck_id"] == truck, "slump_mm"] = config.BAD_SLUMP_MM
    record("SLUMP_OUT_OF_RANGE", slab, truck, flag="SLUMP_PLACED (HOLD)")

    odd = first_sample(_first_pour(pours, "slab_beam", config.INVALID_SAMPLE_FLOOR))
    steady = batch[odd.sample_id]
    steady["noise28"] = np.array([0.0, 0.0, -config.INVALID_CUBE_LOW_FRACTION])
    record("INVALID_SAMPLE", odd.pour_id, odd.truck_id, odd.sample_id, "INVALID_SAMPLE (HOLD)")
    return key, record, info


def _plant_low_group(batch, info, record, shifts):
    """Four consecutive M30 results, on a group boundary, all passing singly but low on average."""
    grade = config.ELEMENT_GRADES["slab_beam"]
    of_grade = info[info["mix_id"] == f"M{grade}"]
    is_valid = of_grade["sample_id"].map(
        lambda s: rules.sample_result(_cube_values(batch[s])[config.ACCEPT_AGE_DAYS])["status"] == "VALID")
    valid = of_grade[is_valid]
    valid = valid.sort_values(["cast_date", "arrival_time", "sample_id"]).reset_index(drop=True)
    size = config.TABLE11_GROUP_SIZE
    start = next(i for i in range(0, len(valid) - size + 1, size)
                 if valid.loc[i, "floor"] >= config.LOW_GROUP_FROM_FLOOR
                 and config.DRIFT_SUPPLIER not in set(valid.loc[i:i + size - 1, "supplier_id"]))
    chosen = valid.iloc[start:start + size]
    for row in chosen.itertuples() if shifts else ():
        batch[row.sample_id]["mu"] = grade + config.LOW_GROUP_MEAN_ABOVE_FCK
    record("LOW_GROUP_MEAN", ";".join(dict.fromkeys(chosen["pour_id"])),
           sample_id=";".join(chosen["sample_id"]), flag="GROUP_MEAN_FAIL (INVESTIGATE)")


def generate(shifts=True):
    """All site tables plus the answer key, as DataFrames.

    shifts=False gives the clean twin: the same random draws without the planted
    weak strengths, to tell planted flags from chance ones.
    """
    if config.R7_P10 is None:
        raise RuntimeError("Run the UCI analysis first: R7 values are missing")
    rng = np.random.default_rng(config.SEED)
    suppliers, mixes = _dimensions()
    pours = _pours(rng)
    trucks = _trucks(rng, pours)
    walls = pours[(pours["element"] == "basement_wall")
                  & (pours["volume_m3"] == config.UNDER_SAMPLED_VOLUME_M3)]
    under_sampled = walls.iloc[0]["pour_id"]
    samples = _samples(rng, pours, trucks, under_sampled)
    batch, info, drift_from = _strengths(rng, pours, mixes, samples, shifts)
    key, record, info = _plant(batch, info, pours, trucks, drift_from, shifts)
    record("UNDER_SAMPLED", under_sampled, flag="UNDER_SAMPLED (HOLD)")
    _plant_low_group(batch, info, record, shifts)

    as_of = (date.fromisoformat(pours["cast_date"].max())
             + timedelta(days=config.AS_OF_DAYS_AFTER_LAST_POUR))
    cubes = []
    for row in info.sort_values("sample_id").itertuples():
        for age, values in _cube_values(batch[row.sample_id]).items():
            tested = date.fromisoformat(row.cast_date) + timedelta(days=age)
            if tested > as_of:
                continue
            for no, value in enumerate(values, 1):
                cubes.append({"cube_id": f"{row.sample_id}-{age:02d}-{no}", "sample_id": row.sample_id,
                              "age_days": age, "cube_no": no, "test_date": tested.isoformat(),
                              "strength_mpa": value})
    return {"suppliers": suppliers, "mixes": mixes, "pours": pours, "deliveries": trucks,
            "samples": samples, "cubes": pd.DataFrame(cubes), "planted": pd.DataFrame(key)}


def load(con, data):
    """Insert the site tables into an already built database."""
    with con:
        for table in SITE_TABLES:
            frame = data[table]
            con.executemany(
                f"INSERT INTO {table} ({','.join(frame.columns)}) VALUES ({','.join('?' * len(frame.columns))})",
                frame.astype(object).to_numpy().tolist())


def run():
    data = generate()
    # The answer key is written before any rule runs.
    data["planted"].to_csv(config.PROCESSED_DIR / "planted_issues.csv", index=False, lineterminator="\n")
    con = build_db.connect(config.DB_PATH)
    load(con, data)
    con.close()
    print("Simulated site data:", ", ".join(f"{t} {len(data[t])}" for t in SITE_TABLES))
