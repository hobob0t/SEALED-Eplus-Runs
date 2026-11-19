# SEALD EnergyPlus Runs

Python tools for preparing and batch-running the LRMF Garden Style prototype in multiple envelope and infiltration scenarios.

## Project layout

```
SEALED-Eplus-Runs/
├── SEALD_Eplus_Gardenstyle.py  # Prepare models and run all scenarios
├── SEALD_load_results.py        # Aggregate time-series CSV results
├── load_htm_results.py          # Summarize totals and loads from HTML tables
├── utils.py                     # Find matching EPW files and IDF/EPW pairs
├── scratch.py                   # idfkit experiment/scratch code
├── dash.py                      # Reserved dashboard script (currently empty)
├── Ceiling Materials Baseline.csv
├── Summary results from CSV Time Series data.xlsx
├── Summary results from HTML tables.xlsx
└── GardenStyle/
    ├── UnmodifiedIDF/
    │   ├── *.idf                # 64 source models; never modified in place
    │   └── Weather/*.epw        # 97 weather files
    ├── Baseline/
    ├── No Ceiling Insulation 10ACH50/
    ├── R19 Ceiling 10ACH50/
    ├── R38 Ceiling 5ACH50/
    └── R38 Ceiling Half Infiltration/
```

Each run folder is named from its source IDF, for example `LRMF-Garden-Prototype_EX_1975_14`. `EX`/`NC` indicate existing/new construction, and the suffix is vintage plus climate zone.

## Requirements

- Python 3
- `idfkit`
- `pandas`
- OpenPyXL support for writing Excel workbooks
- EnergyPlus/ep-Launch available to `idfkit` (the project uses the local idfkit installation and EnergyPlus 23.1-era models)

## Running simulations

From the project root:

```powershell
python SEALD_Eplus_Gardenstyle.py
```

The script finds all `.idf` files in `GardenStyle/UnmodifiedIDF`, resolves each comment-referenced EPW through `utils.find_epw_in_idf`, copies the EPW into the run folder, and creates an in-memory modified model without overwriting the source IDF. It adds timestep output variables for heating, cooling, coil, infiltration, predicted zone sensible load, and unmet setpoint time, then enables CSV output.

Runs are submitted with `idfkit.async_simulate_batch` using up to 64 concurrent jobs.

### Scenarios

The `__main__` block runs five scenarios:

| Scenario | Ceiling modification | Infiltration |
|---|---|---|
| Baseline | No modification | Source model values |
| No Ceiling Insulation 10ACH50 | Removes ceiling insulation layer | 0.5 ACH |
| R19 Ceiling 10ACH50 | Replaces ceiling material with R-19-equivalent insulation | 0.5 ACH |
| R38 Ceiling 5ACH50 | Replaces ceiling material with R-38-equivalent insulation | 0.25 ACH |
| R38 Ceiling Half Infiltration | Replaces ceiling material with R-38-equivalent insulation | Halves ACH in zones containing `Unit` |

`set_ceiling_consol_layer` keeps the 0.1397 m ceiling thickness and calculates conductivity from R-value. `set_infiltration` changes only `ZoneInfiltration:DesignFlowRate` objects with an `Unit` zone name; fixed ACH and halved ACH can be selected independently.

## Loading results

### CSV time series

```powershell
python SEALD_load_results.py
```

This searches the project for files named `eplus.csv`, parses the run folder into label, vintage, climate zone, and scenario, aggregates matching per-zone columns (excluding attic zones), and writes one row per run to:

- `Summary results from CSV Time Series data.xlsx`

It also converts zone sensible-load rate to a 600-second timestep energy estimate. Energy column unit conversion and J-to-kWh conversion lines are currently disabled in the script.

### HTML tables

```powershell
python load_htm_results.py
```

This walks all scenario directories, reads `eplusTable.htm` files through `idfkit.SimulationResult`, extracts site energy and heating/cooling totals, and writes:

- `Summary results from HTML tables.xlsx`

## Utilities

- `utils.find_epw_in_idf(idf_path)` reads the weather filename from IDF comments and searches the IDF directory, sibling `Weather` directories, and parent `Weather` directories.
- `utils.get_idf_epw_pairs(run_folder)` validates directories containing exactly one IDF and one EPW. It is available for rerunning prepared output folders, although no standalone rerun script is currently present.
