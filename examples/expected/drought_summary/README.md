# Independent drought references

annual.csv and coverage.csv were calculated by reference.py using only Python's
csv module, Decimal arithmetic, and explicit calendar loops. The generator does
not import toolkit, pandas, NumPy or the drought implementation. These are
independently calculated reference artifacts; they have not had an external human
review. Review the method and static results before accepting a changed baseline.

For each month, both divisions 7 and 8 must have valid values. The mean is the
unweighted sum divided by two. A year is included only if all 12 monthly means
exist. Drought uses mean PDSI <= -2; extreme drought uses <= -4. Annual mean PDSI
is the sum of the 12 monthly means divided by 12. Missing or sentinel values <= -99
are invalid. April 1992 lacks division 8; 2024 has only January–June. Excluding both
yields 43 complete years (1980–2024).

The tests compare integer counts and coverage exactly and means with absolute
tolerance 1e-10 and relative tolerance 1e-12. Separate hand examples exercise exact
thresholds, equal weighting, missing division observations and missing sentinels.
Expected files are not regenerated during tests. Reference CSVs use LF, UTF-8 and
12 decimal places for means. Results describe fictional classroom data only.
