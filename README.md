# SEALD Runs

Scripts for batch-running EnergyPlus (v23.1) models of the LRMF Garden Style prototype and loading the results.

## Layout

```
SALED Eplus Runs/
├── SEALD_Eplus_Gardenstyle.py   # Prepare and run models (baseline + sealed/insulated)
├── SEALD_just_run.py            # Re-run existing IDF/EPW pairs without modifying them
├── SEALD_load_results.py        # Find eplusout.csv files, build labels, aggregate results
├── utils.py                     # Helpers (find_epw_in_idf, get_idf_epw_pairs)
├── Results.xlsx                 # Hand-curated results
├── aggregated_results.xlsx      # Output of SEALD_load_results.py
└── GardenStyle/                 # Prototype
    ├── UnmodifiedIDF/           # Source IDFs (never modified) and the Weather/ folder of .epw files
    ├── Baseline/                # Run outputs with no envelope changes
    │   └── LRMF-Garden-Prototype_EX_YYYY_NN/   # eplusout.csv, eplustbl.htm, eplusout.sql, ...
    └── Sealed and Insulated/    # Run outputs with envelope upgrades
        └── LRMF-Garden-Prototype_EX_YYYY_NN/
```

Each run folder is named after the source IDF, e.g. `LRMF-Garden-Prototype_EX_1975_14/`. `EX` and `NC` mark existing and new construction; the trailing part (`1975_01`, `2022_11`, `pre-1975_14`) identifies the vintage and climate zone.

## Requirements

- Python 3 with `eppy` and `pandas`
- EnergyPlus 23.1 installed at `C:/EnergyPlusV23-1-0/` (`IDD_PATH` in `SEALD_Eplus_Gardenstyle.py` and `SEALD_just_run.py`; keep it aligned with the IDFs)

## Running simulations

From the project root:

```
python SEALD_Eplus_Gardenstyle.py
```

This globs every `.idf` in `GardenStyle/UnmodifiedIDF/` and, for each one:

1. Finds the EPW weather file named in the IDF (`utils.find_epw_in_idf`; searched in the IDF folder and sibling `Weather/` folders).
2. Adds output variables at `Timestep` frequency: air system heating/cooling/electricity/gas energy, cooling coil latent and total, heating coil energy, infiltration mass, zone predicted sensible load, and heating/cooling setpoint not-met time.
3. Sets ISO 8601 timestamps stamped at the start of each interval.
4. Enables all `OutputControl:Files` outputs (including CSV).
5. Optionally applies scenario envelope changes (see below).
6. Saves the modified IDF and a copy of the EPW into a new run folder under `GardenStyle/<scenario>/<idf stem>/`.
7. Runs EnergyPlus there. Runs are parallelized with a `multiprocessing.Pool` (currently 40 workers; adjust in `__main__`).

The source IDFs under `UnmodifiedIDF/` are never modified.

### Scenarios

Both scenarios are run back-to-back from the same `__main__`:

- **Baseline** (`runs_list_baseline`): output setup only, written to `GardenStyle/Baseline/`.
- **Sealed and Insulated** (`runs_list_sealed`): also upgrades the ceiling to R-38 (changes the `Ceil_Consol_Layer` material conductivity via `make_better_ceiling`) and halves infiltration ACH for zones with "Unit" in their name (`halve_ACH`). Written to `GardenStyle/Sealed and Insulated/`.
- Note: we changed ceiling conductivity but not thickness. All CalBEM models checked so far have the same thickness — recheck when adding more scenarios.

### Re-running without re-preparing

`SEALD_just_run.py` walks a run directory (default `GardenStyle/Baseline`), pairs each `.idf` with the single `.epw` beside it, and re-runs them in parallel. Worker count is sized by available RAM (`choose_worker_count`, default 0.5 GB/run with 1 GB reserve). Useful when the IDFs are already prepared and you just need fresh outputs.

## Loading results

`SEALD_load_results.py` (run from the project root):

- `make_label(path)` builds a readable label from an `eplusout.csv` path and parses out `year` and `climatezone`. Assumes the path layout `<prototype>/<scenario>/<run folder>/eplusout.csv`.
- `get_all_result_files()` recursively finds every `eplusout.csv` under the current directory and returns `(label, year, climatezone, scenario, path)` tuples.
- `load_and_aggregate_columns(path)` sums per-zone columns into the categories listed above, skipping attic zones.
- Running the script directly aggregates every run: converts the sensible load rate to energy (W → J for 10-minute timesteps), converts all numeric columns from J to kWh, sums each column over the year, and writes one row per run to `aggregated_results.xlsx`.
