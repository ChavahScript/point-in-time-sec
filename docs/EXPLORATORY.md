# Exploratory network, added after pre-registration

Version 1, 2026-12-06. Written and committed before the network's first run on real data. This file is not part of [rules/PREREG.md](rules/PREREG.md) and changes nothing in it.

Version 2, 2026-12-07. Sections 4 and 5 say that another platform than the run's can print other last digits in the bootstrap bounds, and EX-T7 lets the four bounds of each entry of `comparisons` differ there by up to 1e-9 of the larger magnitude (5bbca36, LOG 2026-12-07). Sections 1 to 3 are unchanged.

## 1. What it is and what it is not

- One extra model, `mlp`: a small feed-forward network fitted with PyTorch. It is tabular regression, like ridge and the trees (MEASUREMENT 8).
- It was added on 2026-12-06, after the first back-test of the five pre-registered models had run and its tables had been read (`reports/backtest_*.csv`, data through 2026-12-01). Its settings in section 2 were chosen after those results were known, so its result is description, not a test fixed before the data.
- PREREG 4 says: "No model is added. All five are always printed." `mlp` is not added to the back-test or to either lock. It is not in `reports/backtest_*.csv`, not in the headline (ridge against last_year), not in the release files of `lock-2026-12` or `lock-2027-01`, not in `asfiled score`, and not in the model list of the WF tests: WF-6 still means the five models. PREREG, SPEC, the five models, their grids, the scorecard and every file that was in `reports/` on 2026-12-06 stay as they are.
- MEASUREMENT 7 lists "add a sixth model" among the things not to do after a disappointing result. The pre-registered result is not replaced or changed: `mlp` has its own files and its own section of RESULTS, its result is printed whatever it is, and the five models are printed next to it.
- Nothing in section 2 or 3 is changed after the network's own result has been seen. A change would be a new dated section at the end of this file and a second table; the first table stays (MEASUREMENT 1, rule 4).

## 2. The model

The panel rows, features, targets, origins, training rows and label dates are those of ridge and the trees (PREREG 2 to 5, SPEC 19 and 23), taken from `walk.py` without a change.

| What | Setting |
|---|---|
| Training rows R(T) | `walk.training_rows`: grid rows before T whose label was known on or before T (WF-1, WF-7, P11). Fewer than 500 rows: no forecast |
| Inputs | f1 to f25 as ridge gets them (`walk.ridge_features`: 0 for a missing number, f23 to f25 say which), each column standardised with the mean and population deviation of the training rows (as RG-1); a column without deviation is divided by 1 |
| Target | z = (label - y4) / s, clipped to [-5, 5] in training only |
| Forecast | y4 + s times the network's output; below zero it becomes zero |
| Network | 25 inputs, two hidden layers of 32 units with ReLU, one output, float64 |
| Start values | weights and biases uniform in plus or minus 1 / sqrt(inputs of the layer), as PyTorch's default, drawn from a generator whose seed is the origin written as the number YYYYMMDD |
| Loss | mean absolute error of z |
| Optimiser | AdamW with PyTorch's defaults: learning rate 0.001, weight decay 0.01 |
| Passes | 100 passes over the training rows, in batches of 256 rows, in an order drawn from the same generator. No early stopping, no validation split, no grid |
| Determinism | one thread, `torch.use_deterministic_algorithms(True)`, the seed above; the thread count, the deterministic flag and PyTorch's global random state are restored after each fit |
| Intervals | 80% split conformal intervals from the network's own residuals at the 8 grid origins before T (SPEC 24, PREREG 6), with `conformal_offsets` and `conformal_interval` of `scorecard.py`. So the network also forecasts the 8 burn-in origins |

Why this model and these settings. A feed-forward network is the simplest model here that can combine the 25 columns in a non-linear way, which ridge cannot, and that does it without the step functions of the trees. The training sets are small and the columns are fixed, so two hidden layers of 32 units are enough. The loss is the absolute error because the score, MASE, is a mean absolute error of z, and the trees use the same loss. The optimiser keeps the library's defaults and the number of passes is fixed, so no setting is chosen on the data: a grid tuned on V, as for ridge and the trees, would be one more choice made after the five results were known.

## 3. Sample and measures

- Origins: 2018-01-10 to 2026-10-10 are scored; 2016-01-10 to 2017-10-10 are the burn-in, used only for intervals. Data through 2026-12-01, the D of the pre-registered back-test.
- Sample: the common sample of the five models (WF-6) in `reports/backtest_forecasts.csv`, limited to rows where `mlp` has a forecast. The rows that `mlp` loses are counted. Each shared row must have the same target, scale, same quarter last year, label, label date and reason as in that file.
- Measures, with the functions of `report.py` and `scorecard.py`: MASE, median scaled error, median relative error, win rate against last_year, coverage and mean scaled width, for all six models on that sample, on all origins and without the origins of 2020.
- Named before the run, one comparison: `mlp` against ridge, the mean of the scaled error of ridge minus that of `mlp` (above 0: `mlp` better), with the two-way bootstrap of SPEC 26 (2,000 draws, seed 20270110) and the blocks of four. Printed as description: `mlp` against last_year in the same form, and the coverage of `mlp` with the same bootstrap.
- Wording: the README line names the MASE of `mlp`, ridge and last_year on the same rows and the comparison with ridge with its interval. If `mlp` is behind ridge, the line says so first. If the interval includes zero, it says "it is not separated from zero" (MEASUREMENT 7). The words of MEASUREMENT 8 apply: "a small feed-forward network (PyTorch)", never "AI model" or "deep learning".

## 4. Commands and files

torch comes from the optional dependency group `exploratory` (CPU wheels from the PyTorch index). `uv sync --locked`, which the lock checklist runs, does not install it, and the lock does not import it.

```
uv sync --locked --group exploratory
OMP_NUM_THREADS=1 uv run --group exploratory python scripts/exploratory_torch.py --data-through 2026-12-01
```

The command reads `data/panel/` (`panel_grid.csv` and `meta.json`, from `asfiled panel build`) and `reports/backtest_forecasts.csv`, and writes two files, nothing else:

- `reports/exploratory_torch_backtest.csv`: one line per origin and company, burn-in and scored origins, with the columns of `reports/backtest_forecasts.csv` and the model `mlp`.
- `reports/exploratory_torch_summary.json`: `run` (command, commit, time, seconds, platform, hashes of the files read and written) and `tables` (the measures of section 3).

It is run twice; the second run writes into another folder (`--out`), and the CSV file and the `tables` part must be the same bytes. The same bytes hold on one platform. The bootstrap bounds are means computed with BLAS matrix products, whose last bits depend on the BLAS library and the CPU, so another platform can print other last digits there (LOG 2026-12-07); EX-T7 allows for that and nothing else. `uv sync --locked` afterwards removes torch again.

## 5. Tests

`uv run --group exploratory pytest -q -m m5_1`. The marker `m5_1` is not a step of the plan and is not in `tests/done.txt`; without `-m m5_1` these tests are deselected, also in `uv run pytest -q`. CI runs them in their own job, `exploratory`.

| ID | Input | Expected |
|---|---|---|
| EX-T1 | the network alone on invented rows | same seed: same bytes, another seed: other numbers; it learns a plain linear relation; targets beyond 5 give the same fit as 5; a forecast does not change when other new rows change; inputs unchanged; a missing number is refused; thread count, deterministic flag and global random state as before |
| EX-T2 | back-test of `mlp` on invented rows, twice in one process and once in each of two processes | the same bytes |
| EX-T3 | PL-T1 with `mlp`: the store of PL-T1 (seed 7), at an origin T where an earlier row's label became known after T | leak off: P10 and P11 hold; leak on: the forecasts of `mlp` at T change when facts after T change (P10 fails), and P11 fails |
| EX-T4 | PL-T2 with `mlp`: features computed at T | P11 fails on the training rows that `mlp` is fitted on; with the leak off it holds |
| EX-T5 | `walk.py`, `lock.py`, `score.py`, `report.py`, `panel.py`, `cli.py`, `dashboard.py` | none of them contains the words `exploratory`, `torch` or `mlp`; `report.MODELS` holds the five models |
| EX-T6 | invented forecasts of the five models and of `mlp` | the five models' lines of the summary equal `report.overall_table`; the lines and the comparisons of `mlp` equal the scorecard and bootstrap functions applied directly |
| EX-T7 | the committed files | the `tables` of the summary equal a recomputation from the two forecast files; on another platform than the run's (`run.platform` with `system`, `machine` and `numpy` as `platform.platform()`, `platform.machine()` and `numpy.__version__` give them), the bounds `lo`, `hi`, `lo_blocks_of_4` and `hi_blocks_of_4` of each entry of `comparisons` may each differ by up to 1e-9 of the larger magnitude, and everything else is exact; the five models' lines equal `reports/backtest_overall.csv`, the hashes fit |
| EX-T8 | the harness around the network, with a network that returns -100 | 499 training rows: no forecast; 500: one per row, each 0 with the note `floored`; the seed is the origin as YYYYMMDD |
