import config
from src import seed_study


def test_one_row_per_seed_and_method_and_the_project_seed_is_restored():
    before = config.SEED
    rows = seed_study.run_seeds([config.SEED, 7])
    assert config.SEED == before
    assert len(rows) == 2 * len(seed_study.METHODS)
    assert set(rows["method"]) == set(seed_study.METHODS)


def test_shares_are_counted_from_the_rows():
    rows = seed_study.run_seeds([config.SEED])
    table = seed_study.summarise(rows).set_index("method")
    assert table.loc["28D", "detected_pct"] == 100
    assert table.loc["TABLE11", "false_alarm_pct"] is None
