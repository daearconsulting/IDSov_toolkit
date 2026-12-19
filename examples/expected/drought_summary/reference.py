"""Independent Decimal/CSV oracle: never imports toolkit or pandas.

Regenerate reference files only after independently reviewing the method/results.
"""

import csv
from decimal import Decimal
from pathlib import Path


def reference(path):
    cells = {}
    years = set()
    with Path(path).open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            year, month, _ = map(int, row["date"].split("-"))
            division = int(row["division"])
            if division not in (7, 8):
                continue
            key = (year, month, division)
            if key in cells:
                raise ValueError("Duplicate observation")
            value = Decimal(row["pdsi"]) if row["pdsi"] else None
            cells[key] = value if value is not None and value > -99 else None
            years.add(year)
    annual, coverage = [], []
    for year in range(min(years), max(years) + 1):
        means = []
        for month in range(1, 13):
            values = [cells.get((year, month, d)) for d in (7, 8)]
            if all(value is not None for value in values):
                means.append(sum(values) / 2)
        included = len(means) == 12
        coverage.append([year, len(means), included, 12 - len(means)])
        if included:
            annual.append(
                [
                    year,
                    f"{sum(means) / 12:.12f}",
                    sum(value <= -2 for value in means),
                    sum(value <= -4 for value in means),
                ]
            )
    return annual, coverage


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[3]
    annual, coverage = reference(root / "examples/data/synthetic_pdsi.csv")
    for filename, header, rows in [
        (
            "annual.csv",
            ["year", "mean_pdsi", "drought_months", "extreme_months"],
            annual,
        ),
        (
            "coverage.csv",
            ["year", "valid_months", "included", "excluded_months"],
            coverage,
        ),
    ]:
        with (
            Path(__file__)
            .with_name(filename)
            .open("w", newline="", encoding="utf-8") as f
        ):
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(header)
            writer.writerows(rows)
