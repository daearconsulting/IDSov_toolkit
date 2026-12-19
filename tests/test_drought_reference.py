"""Scientific references independently calculated with Decimal and hand examples."""

from pathlib import Path

import pandas as pd
import pytest

from toolkit.drought import prepare_annual
from toolkit.workflows import drought_summary_v1, load_workflow

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = ROOT / "examples/expected/drought_summary"


def assert_reference(output):
    annual = pd.read_csv(output / "annual.csv")
    expected = pd.read_csv(EXPECTED / "annual.csv")
    assert len(annual) == len(expected) == 43
    for column in ("year", "drought_months", "extreme_months"):
        assert annual[column].tolist() == expected[column].tolist()
    assert annual.mean_pdsi.tolist() == pytest.approx(
        expected.mean_pdsi.tolist(), abs=1e-10, rel=1e-12
    )
    pd.testing.assert_frame_equal(
        pd.read_csv(output / "coverage.csv"), pd.read_csv(EXPECTED / "coverage.csv")
    )
    assert set(pd.read_csv(output / "coverage.csv").query("not included").year) == {
        1992,
        2024,
    }


def test_adapter_against_independent_static_reference(tmp_path):
    workflow = load_workflow(ROOT / "examples/workflows/drought_summary.yaml")
    drought_summary_v1(ROOT / "examples/data/synthetic_pdsi.csv", tmp_path, workflow)
    assert_reference(tmp_path)
    monthly = pd.read_csv(tmp_path / "monthly.csv")
    assert len(monthly) == 45 * 12
    assert {"division_7_pdsi", "division_8_pdsi"} <= set(monthly)
    missing = monthly[monthly.date == "1992-04-01"].iloc[0]
    assert missing.division_count == 1 and pd.isna(missing.pdsi_avg)


def test_equal_weighting_threshold_boundaries_and_missing_years():
    rows = []
    values = [(-1, -3), (-3, -5), (-1.999, -1.999), (-3.999, -3.999)]
    for year in (2000, 2001):
        for month in range(1, 13):
            for division, value in zip(
                (7, 8), values[month - 1] if month <= 4 else (0, 0)
            ):
                if (year, month, division) != (2001, 4, 8):
                    rows.append(
                        dict(
                            date=f"{year}-{month:02d}-01", division=division, pdsi=value
                        )
                    )
    monthly, annual, coverage = prepare_annual(pd.DataFrame(rows), [7, 8])
    assert monthly.pdsi_avg.iloc[:4].tolist() == pytest.approx([-2, -4, -1.999, -3.999])
    assert annual.year.tolist() == [2000]
    assert annual.drought_months.tolist() == [3]
    assert annual.extreme_months.tolist() == [1]
    assert annual.mean_pdsi.iloc[0] == pytest.approx(-11.998 / 12)
    assert coverage.valid_months.tolist() == [12, 11]


def test_missing_value_sentinel_excludes_whole_year():
    frame = pd.DataFrame(
        [
            {
                "date": f"{year}-{month:02d}-01",
                "division": d,
                "pdsi": -99 if (year, month, d) == (2001, 1, 8) else 0,
            }
            for year in (2000, 2001)
            for month in range(1, 13)
            for d in (7, 8)
        ]
    )
    monthly, annual, coverage = prepare_annual(frame, [7, 8])
    assert annual.year.tolist() == [2000]
    assert coverage.valid_months.tolist() == [12, 11]
    assert monthly.iloc[12].division_count == 1


@pytest.mark.parametrize(
    "content",
    [
        "date,division,pdsi,extra\n2000-01-01,7,0,x\n",
        "date,division,pdsi\n2000-01-15,7,0\n",
        "date,division,pdsi\n2000-01-01,7.5,0\n",
        "date,division,pdsi\n,7,0\n",
    ],
)
def test_adapter_rejects_malformed_observations(tmp_path, content):
    source = tmp_path / "bad.csv"
    source.write_text(content)
    workflow = load_workflow(ROOT / "examples/workflows/drought_summary.yaml")
    with pytest.raises(ValueError):
        drought_summary_v1(source, tmp_path, workflow)
    assert not (tmp_path / "annual.csv").exists()
