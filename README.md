# SEALD Runs

Scripts for batch-running EnergyPlus (v23.1) models of the LRMF Garden Style prototype and loading the results.

## Layout

```
Runs/
├── SEALD_load_results.py        # Finds eplusout.csv files and builds labels
└── GardenStyle/                 # Prototype
    ├── Baseline/                # Unmodified models
    │   ├── *.idf, Weather/      # Input models and weather files
    │   ├── SEALD_Eplus.py       # Prepare and run models
    │   └── utils.py             # Helpers (e.g. find the EPW referenced by an IDF)
    └── Seal and Insul/          # Same models with envelope upgrades
        ├── SEALD_Eplus.py
        └── utils.py
```

Each run writes to a folder named after the IDF, e.g. `LRMF-Garden-Prototype_EX_pre-1975_14/`, containing `eplusout.csv`, `eplustbl.htm`, `eplusout.sql`, etc. `EX` and `NC` in the name are existing and new construction; the trailing part (`1975_01`, `2022_11`, `pre-1975_14`) identifies the vintage and variant.

## Requirements

- Python 3 with `eppy` and `pandas`
- EnergyPlus 23.1 installed at `C:/EnergyPlusV23-1-0/` (`IDD_PATH` in `SEALD_Eplus_baseline.py`; keep it aligned with the IDFs)

## Running simulations

From a scenario folder (`Baseline` or `Seal and Insul`) containing the `.idf` files:

```
python SEALD_Eplus.py
```

For each `.idf` in the current directory it:

1. Finds the EPW weather file named in the IDF (`utils.find_epw_in_idf`; searched in the IDF folder and `Weather` folders).
2. Adds output variables at `Timestep` frequency: air system heating/cooling energy, zone predicted sensible heating load, and zone infiltration sensible/latent gains and losses.
3. Sets ISO 8601 timestamps stamped at the start of each interval.
4. Enables all `OutputControl:Files` outputs (including CSV).
5. Saves the modified IDF and a copy of the EPW into a new run folder.
6. Runs EnergyPlus there. Models are run in parallel (CPU count - 1 workers). Ctrl+C stops all workers.

The source IDFs are never modified.

### Scenario differences

- **Baseline**: output setup only.
- **Seal and Insul**: also upgrades the ceiling to R-38 (changes `Ceil_Consol_Layer` conductivity) and halves infiltration ACH for zones with "Unit" in their name.
- Note: we changed conductivity but not thickness. We found that these CalBEM models all have the same thickness (at least so far. We should recheck that later when we do more scenarios)

## Loading results

`SEALD_load_results.py` (run from `Runs/`):

- `make_label(path)` builds a readable label from an `eplusout.csv` path: prototype, scenario and run (e.g. `GardenStyle Seal and Insul pre-1975_14`). It assumes the path layout `<prototype>/<scenario>/<run folder>/eplusout.csv`.
- `get_all_result_files()` recursively finds every `eplusout.csv` under the current directory and returns a list of `{label: path}` dicts, for use as plot labels.
- Running the script directly writes these to `result_file_info.csv`.
