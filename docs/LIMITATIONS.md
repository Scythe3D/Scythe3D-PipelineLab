# Limitations

Milestone 3 implements the approved local execution model, but workloads remain bounded local pandas jobs.

- Execution uses in-memory pandas inside an isolated subprocess; there is no distributed execution, cloud offload, or untrusted-code sandbox.
- Very large joins/transforms are constrained by row/column/memory/artifact budgets and may fail rather than silently truncate.
- Subprocess startup adds overhead to each run; one heavy run executes at a time.
- XLSX export uses openpyxl and is subject to the same artifact budget as CSV.
- Preview rows are bounded for UI responsiveness; complete exported artifacts are available only for successful runs.
- XLSX import supports worksheet selection but does not yet implement deeper workbook inspection.
- CSV delimiter/encoding detection is heuristic and records warnings.
- Column type inference is structural and may classify mixed object columns conservatively.
- Windows scripts assume standard Python/Node install locations or PATH availability.
