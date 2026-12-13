-- Raw site tables (all site data is simulated) and UCI lab tables.

CREATE TABLE suppliers (
    supplier_id     TEXT PRIMARY KEY NOT NULL,
    name            TEXT NOT NULL,
    plant_location  TEXT NOT NULL,
    sd_factor       REAL NOT NULL CHECK (sd_factor > 0)
) STRICT;

CREATE TABLE mixes (
    mix_id           TEXT PRIMARY KEY NOT NULL,
    grade            TEXT NOT NULL UNIQUE,
    fck_mpa          REAL NOT NULL CHECK (fck_mpa > 0),
    assumed_sd_mpa   REAL NOT NULL CHECK (assumed_sd_mpa > 0),
    target_mean_mpa  REAL NOT NULL CHECK (target_mean_mpa > fck_mpa),
    slump_min_mm     INTEGER NOT NULL CHECK (slump_min_mm >= 0),
    slump_max_mm     INTEGER NOT NULL CHECK (slump_max_mm <= 300),
    max_wc_ratio     REAL NOT NULL CHECK (max_wc_ratio > 0 AND max_wc_ratio < 1),
    CHECK (slump_min_mm < slump_max_mm),
    CHECK (grade = 'M' || CAST(fck_mpa AS INTEGER))
) STRICT;

CREATE TABLE pours (
    pour_id       TEXT PRIMARY KEY NOT NULL,
    cast_date     TEXT NOT NULL CHECK (cast_date IS date(cast_date)),
    floor         INTEGER NOT NULL,
    element       TEXT NOT NULL
                  CHECK (element IN ('raft', 'basement_wall', 'column_wall', 'slab_beam')),
    mix_id        TEXT NOT NULL REFERENCES mixes (mix_id),
    supplier_id   TEXT NOT NULL REFERENCES suppliers (supplier_id),
    volume_m3     REAL NOT NULL CHECK (volume_m3 > 0),
    is_simulated  INTEGER NOT NULL CHECK (is_simulated IN (0, 1))
) STRICT;

CREATE TABLE deliveries (
    truck_id      TEXT PRIMARY KEY NOT NULL,
    pour_id       TEXT NOT NULL REFERENCES pours (pour_id),
    arrival_time  TEXT NOT NULL
                  CHECK (arrival_time IS strftime('%Y-%m-%dT%H:%M', arrival_time)),
    volume_m3     REAL NOT NULL CHECK (volume_m3 > 0),
    slump_mm      INTEGER NOT NULL CHECK (slump_mm BETWEEN 0 AND 300),
    placed        INTEGER NOT NULL CHECK (placed IN (0, 1)),
    UNIQUE (truck_id, pour_id)          -- target of the samples foreign key
) STRICT;

CREATE TABLE samples (
    sample_id  TEXT PRIMARY KEY NOT NULL,
    pour_id    TEXT NOT NULL REFERENCES pours (pour_id),
    truck_id   TEXT NOT NULL UNIQUE,    -- one sample per truck
    sample_no  INTEGER NOT NULL CHECK (sample_no >= 1),
    UNIQUE (pour_id, sample_no),
    -- the sampled truck must belong to the same pour (IS 4926: sample at discharge)
    FOREIGN KEY (truck_id, pour_id) REFERENCES deliveries (truck_id, pour_id)
) STRICT;

-- Only concrete that went into the structure can be sampled.
CREATE TRIGGER samples_truck_must_be_placed
BEFORE INSERT ON samples
WHEN (SELECT placed FROM deliveries WHERE truck_id = NEW.truck_id) = 0
BEGIN
    SELECT RAISE(ABORT, 'sampled truck was not placed');
END;

CREATE TABLE cubes (
    cube_id       TEXT PRIMARY KEY NOT NULL,
    sample_id     TEXT NOT NULL REFERENCES samples (sample_id),
    age_days      INTEGER NOT NULL CHECK (age_days IN (7, 28, 56)),
    cube_no       INTEGER NOT NULL CHECK (cube_no >= 1),
    test_date     TEXT NOT NULL CHECK (test_date IS date(test_date)),
    strength_mpa  REAL NOT NULL CHECK (strength_mpa > 0),
    UNIQUE (sample_id, age_days, cube_no)
) STRICT;

CREATE INDEX ix_pours_mix ON pours (mix_id);
CREATE INDEX ix_pours_supplier ON pours (supplier_id);
CREATE INDEX ix_pours_cast_date ON pours (cast_date);
CREATE INDEX ix_deliveries_pour ON deliveries (pour_id);

-- UCI lab data: strength-gain behaviour only, never site results.
CREATE TABLE uci_clean (
    mix_id                  TEXT NOT NULL,
    age_days                INTEGER NOT NULL CHECK (age_days > 0),
    cement_kg_m3            REAL NOT NULL,
    slag_kg_m3              REAL NOT NULL,
    flyash_kg_m3            REAL NOT NULL,
    water_kg_m3             REAL NOT NULL,
    superplasticizer_kg_m3  REAL NOT NULL,
    coarse_agg_kg_m3        REAL NOT NULL,
    fine_agg_kg_m3          REAL NOT NULL,
    strength_mpa            REAL NOT NULL CHECK (strength_mpa > 0),
    n_tests                 INTEGER NOT NULL CHECK (n_tests >= 1),
    binder_kg_m3            REAL NOT NULL,
    wb_ratio                REAL NOT NULL,
    scm_pct                 REAL NOT NULL,
    mix_type                TEXT NOT NULL,
    out_of_range            INTEGER NOT NULL CHECK (out_of_range IN (0, 1)),
    PRIMARY KEY (mix_id, age_days)
) STRICT;

CREATE TABLE uci_ratios (
    mix_id            TEXT PRIMARY KEY NOT NULL,
    mix_type          TEXT NOT NULL,
    wb_ratio          REAL NOT NULL,
    strength_7d_mpa   REAL NOT NULL CHECK (strength_7d_mpa > 0),
    strength_28d_mpa  REAL NOT NULL CHECK (strength_28d_mpa > 0),
    ratio_7_28        REAL NOT NULL CHECK (ratio_7_28 > 0)
) STRICT;
