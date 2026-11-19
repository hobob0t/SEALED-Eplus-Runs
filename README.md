# SEALD EnergyPlus Runs

Python tools for preparing and running EnergyPlus simulations for the LRMF Garden Style prototype under different envelope and infiltration scenarios.

## Project layout

```text
SEALED-Eplus-Runs/
├── SEALED Run Eplus.py            # Prepare models and run simulation scenarios
├── load_csv_results.py            # Aggregate EnergyPlus time-series CSV results
├── load_htm_results.py            # Summarize results from EnergyPlus HTML tables
├── utils.py                       # Resolve EPW weather files and IDF/EPW pairs
├── scratch.py                     # idfkit experiments
├── GardenStyle/
│   ├── UnmodifiedIDF/
│   │   ├── *.idf                  # Source models; not modified in place
│   │   └── Weather/*.epw          # Referenced weather files
│   └── <scenario>/<source IDF>/   # Simulation output directories
├── Summary results from CSV Time Series data.xlsx
└── Summary results from HTML tables.xlsx
```

Each scenario output directory contains a subdirectory for each source IDF. The script copies the matching EPW file into that run directory and passes an in-memory modified model to idfkit; it does not overwrite the source IDF.

## Requirements

- Python 3
- `idfkit`
- `pandas`
- `openpyxl` for writing Excel workbooks
- An EnergyPlus installation supported by the local `idfkit` installation

## Running simulations

From the project root, run:

```powershell
python "SEALED Run Eplus.py"
```

The script finds IDF files in `GardenStyle/UnmodifiedIDF`, resolves the EPW filename referenced in each IDF's comments using `utils.find_epw_in_idf`, and creates jobs for each scenario defined in the script's `runs` list. Each model requests timestep reports for heating, cooling, coil energy, infiltration, sensible load, and unmet setpoint time, and enables CSV output. The combined job list is submitted to `idfkit.async_simulate_batch` with up to 64 simulations running concurrently. Progress and configuration messages are logged at INFO level.

### Scenario configuration

Each entry in the `runs` list has this form:

```python
(scenario_name, ceiling_R, halve_infiltration, fixed_ACH, wall_R)
```

R-values apply to the added ceiling or wall layer, not the full assembly. Use `None` to leave a construction unchanged; a ceiling R-value of `0` removes the added ceiling insulation. Infiltration changes apply only to `ZoneInfiltration:DesignFlowRate` objects whose zone name contains `Unit`. When `halve_infiltration` is true, the existing ACH is halved; a specified `fixed_ACH` is then applied afterward and determines the final value.

The current script defines 17 scenarios:

| Ceiling R | Infiltration setting | Wall R values |
|---|---|---|
| Unchanged | Unchanged | Unchanged |
| 1.65 | 0.5 ACH | Unchanged, 2.26, 8, 11 |
| 19 | 0.5 ACH | Unchanged, 2.26, 8, 11 |
| 38 | 0.25 ACH | Unchanged, 2.26, 8, 11 |
| 38 | Halve existing ACH | Unchanged, 2.26, 8, 11 |

The baseline assemblies provide R3.4 at the wall (including R1.14 outside the added layer) and R2.1 at the ceiling (including R0.45 outside the added layer). The insulation helpers preserve the added layer's thickness and calculate its conductivity from the requested R-value.

## Loading results

### CSV time series

```powershell
python load_csv_results.py
```

This searches recursively for `eplus.csv` files, aggregates matching time-series columns while excluding attic columns, and writes one summary row per run to `Summary results from CSV Time Series data.xlsx`. It also computes a timestep energy estimate from the zone sensible-load rate using a 600-second interval. The script's J-to-kWh conversion example remains disabled.

### HTML tables

```powershell
python load_htm_results.py
```

This processes scenario run directories containing `eplusTable.htm`, extracts site energy and heating/cooling totals, and writes `Summary results from HTML tables.xlsx`.

## Utilities

- `utils.find_epw_in_idf(idf_path)` reads the weather filename from IDF comments and searches the IDF directory and its parent `Weather` directories.
- `utils.get_idf_epw_pairs(run_folder)` locates and validates IDF/EPW pairs under a run folder. It can support rerunning prepared output folders.
