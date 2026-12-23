"""All thresholds and settings. Logic in src/ and sql/ must read from here.

Each value is tagged either with its IS clause or with OWN RULE (my choice).
The same values are mirrored into the `rules` table.
"""
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW_UCI_CSV = ROOT / "data" / "raw" / "data.csv"
PROCESSED_DIR = ROOT / "data" / "processed"
SQL_DIR = ROOT / "sql"
OUTPUT_DIR = ROOT / "outputs"
POWERBI_DIR = OUTPUT_DIR / "powerbi"
DB_PATH = OUTPUT_DIR / "concrete_qc.db"

SEED = 42  # OWN RULE: fixed so re-runs give identical output

# --- IS 456 Table 8 (as in Amendment 4): assumed standard deviation, N/mm2, by grade fck ---
ASSUMED_SD_MPA = {
    10: 3.5, 15: 3.5,
    20: 4.0, 25: 4.0,
    30: 5.0, 35: 5.0, 40: 5.0, 45: 5.0, 50: 5.0,
}
# Table 8 note: add 1 N/mm2 where site control is weaker than assumed.
WEAK_SITE_CONTROL = False
WEAK_SITE_CONTROL_ADD_MPA = 1.0

# --- IS 10262:2019 Cl. 4.2: target mean = max(fck + K * s, fck + X) ---
TARGET_MEAN_K = 1.65
TARGET_MEAN_X_MPA = {       # Table 1, by grade fck
    10: 5.0, 15: 5.0,
    20: 5.5, 25: 5.5,
    30: 6.5, 35: 6.5, 40: 6.5, 45: 6.5, 50: 6.5,
}
MIN_RESULTS_FOR_ESTABLISHED_SD = 30

# --- IS 456 Cl. 15.2.2: sampling frequency ---
# (upper volume of band in m3, samples required)
SAMPLING_BANDS = ((5, 1), (15, 2), (30, 3), (50, 4))
SAMPLING_EXTRA_STEP_M3 = 50   # above 50 m3: +1 per additional 50 m3 or part

# --- Test ages in days ---
EARLY_AGE_DAYS = 7     # early warning only (IS 456 Cl. 15.1.1)
ACCEPT_AGE_DAYS = 28   # acceptance (IS 456 Cl. 15.1.1)
LATE_AGE_DAYS = 56     # OWN RULE: spare cubes for a held pour

# --- IS 456 Cl. 15.4: validity of a sample ---
CUBES_PER_SAMPLE = 3
MAX_CUBE_DEVIATION_PCT = 15.0

# --- IS 456 Cl. 16.1, Table 11, as amended (M15 and above) ---
# The pre-amendment fck+4 / fck-4 for M20+ is deliberately NOT used.
TABLE11_GROUP_SIZE = 4
TABLE11_SD_FACTOR = 0.825
TABLE11_ROUND_TO_MPA = 0.5
TABLE11_MEAN_MARGIN_MPA = 3.0        # group mean >= fck + this (at least)
TABLE11_INDIVIDUAL_MARGIN_MPA = 3.0  # each result >= fck - this

# --- IS 456 Cl. 17.4: core acceptance ---
CORE_MIN_COUNT = 3           # Cl. 17.4.1
CORE_MEAN_MIN_FRACTION = 0.85
CORE_SINGLE_MIN_FRACTION = 0.75

# --- UCI cleaning and analysis (OWN RULE) ---
UCI_EXPECTED_SHAPE = (1030, 9)
UCI_AGE_RANGE_DAYS = (1, 365)
UCI_STRENGTH_RANGE_MPA = (2.0, 85.0)
UCI_WB_RANGE = (0.2, 0.9)
MIX_ID_DECIMALS = 1
MIN_OPC_PAIRS = 10          # fewer OPC_only pairs than this: use all mixes
TEST_SIZE = 0.2             # share of mixes held out

# --- IS 456 Table 5: durability limit for reinforced concrete ---
EXPOSURE = "moderate"        # OWN RULE: assumed exposure of the simulated site
MAX_WC_RATIO = {"mild": 0.55, "moderate": 0.50, "severe": 0.45,
                "very_severe": 0.45, "extreme": 0.40}

# --- Strength-age ratios (OWN RULE, derived from UCI data) ---
# BEGIN GENERATED (written by src/uci_analysis.py, do not edit by hand)
R7_MEDIAN = 0.6462  # basis: OPC_only
R7_P10 = 0.5513
R7_N = 45
# END GENERATED

# --- CUSUM (OWN RULE; NIST/SEMATECH e-Handbook 6.3.2.3.1) ---
CUSUM_K = 0.5
CUSUM_H = -4.0

# --- Simulated site (OWN RULE) ---
START_DATE = date(2025, 1, 6)
AS_OF_DAYS_AFTER_LAST_POUR = 10  # as-of date, so that some results are pending
TRUCK_VOLUME_M3 = 7.0
# Specified slump 125 mm (project spec, pumped RMC); IS 4926 Cl. 6.2.1 allows +/-25 mm
# or 1/3 of the specified value, whichever is less, so 100-150 mm.
SLUMP_MIN_MM = 100
SLUMP_MAX_MM = 150
SLUMP_SD_MM = 12.0
SLUMP_ROUND_MM = 5
CUBE_NOISE_SD = 0.035
R7_SIM_SD = 0.04

SUPPLIER_BLOCK = 20   # pours; each block holds the exact shares, in random order
SUPPLIERS = {
    "A": {"share": 0.45, "sd_factor": 0.90, "bias_mpa": 0.0},
    "B": {"share": 0.35, "sd_factor": 1.00, "bias_mpa": 0.0},
    "C": {"share": 0.20, "sd_factor": 1.15, "bias_mpa": 0.0},
}

ELEMENT_GRADES = {
    "raft": 40,
    "basement_wall": 35,
    "column_floors_B1_7": 40,
    "column_floors_8_15": 35,
    "column_floors_16_22": 30,
    "slab_beam": 30,
}

# --- Simulated tower schedule (OWN RULE) ---
BASEMENT_FLOOR, RAFT_FLOOR, TOP_FLOOR = -1, -2, 22    # ground floor is 0
RAFT_POURS, RAFT_GAP_DAYS = 4, 4
BASEMENT_WALL_POURS = 3
FLOOR_CYCLE_DAYS = 7
COLUMN_LEAD_DAYS = (2, 3)        # columns are cast this many days before the slab
MONSOON_MONTHS = (7, 8, 9)
MONSOON_MAX_SLIP_DAYS = 4
POUR_VOLUME_M3 = {"raft": (300, 600), "basement_wall": (40, 80),
                  "column_wall": (15, 35), "slab_beam": (60, 110)}
FIRST_TRUCK_HOUR, TRUCK_INTERVAL_MIN = 6, 10

# --- Planted problems (OWN RULE; CLAUDE.md 6.4, docs/DECISIONS.md) ---
DRIFT_SUPPLIER, DRIFT_START_FLOOR, DRIFT_DAYS, DRIFT_SIZE_SD = "C", 9, 42, 1.0
BAD_BATCH_FLOOR, BAD_BATCH_BELOW_FCK_MPA = 12, 5.0
BAD_SLUMP_FLOOR, BAD_SLUMP_MM = 6, 200
INVALID_SAMPLE_FLOOR, INVALID_CUBE_LOW_FRACTION = 10, 0.25
UNDER_SAMPLED_VOLUME_M3 = 55                       # a basement wall pour
LOW_GROUP_FROM_FLOOR, LOW_GROUP_MEAN_ABOVE_FCK = 3, 1.5

# --- Seed study (OWN RULE): the drift test repeated on other simulated sites ---
STUDY_SEEDS = 100
