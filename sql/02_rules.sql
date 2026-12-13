-- Every threshold the checks use. Rows are written from config.py by src/build_db.py.

CREATE TABLE rules (
    rule_id        TEXT PRIMARY KEY NOT NULL,
    description    TEXT NOT NULL,
    threshold      REAL,              -- NULL for a rule with no number
    unit           TEXT,
    source_clause  TEXT NOT NULL,     -- an IS clause, or 'OWN RULE'
    is_code        INTEGER NOT NULL CHECK (is_code IN (0, 1)),
    checked        TEXT CHECK (checked IN ('A', 'B', 'C')),  -- see docs/IS_CODES.md
    rationale      TEXT,
    CHECK (threshold IS NOT NULL OR rule_id = 'AFFECTED_QUANTITY'),
    CHECK (is_code = (source_clause <> 'OWN RULE')),
    CHECK (is_code = 0 OR checked IS NOT NULL),
    CHECK (is_code = 1 OR rationale IS NOT NULL)
) STRICT;

-- Recommended action per pour status, filled from src/rules.py.
CREATE TABLE actions (
    status  TEXT PRIMARY KEY NOT NULL,
    action  TEXT NOT NULL
) STRICT;

-- IS 456 Cl. 15.2.2: samples required up to each volume; above the last band
-- rule SAMPLING_EXTRA_STEP applies.
CREATE TABLE sampling_bands (
    max_volume_m3  REAL PRIMARY KEY NOT NULL CHECK (max_volume_m3 > 0),
    samples        INTEGER NOT NULL CHECK (samples >= 1)
) STRICT;
