"""Extract selected EnergyPlus results from each run's ``eplusTable.htm``.

The directory layout supplies the run metadata, while the HTML tables supply
the energy values. The resulting records are collected into one Excel file.
"""

import idfkit
from idfkit.simulation.parsers.html import HTMLResult
from multiprocessing import Pool
import pandas as pd
from pathlib import Path
import re
import logging

logger = logging.getLogger(__name__)


def make_label(path):
    """Return display and scenario fields parsed from a simulation directory.

    Expected layout:
        GardenStyle/<group>/<scenario>/<run directory>

    The scenario name contains four hyphen-separated fields. Run directory
    names may have an ``EX_`` or ``NC_`` prefix before the year and climate
    zone; strip that prefix when present so the label uses the actual run.
    """
    p = Path(path)
    run_dir = p
    scenario = p.parent.name
    # Keep the scenario parts separate because they are also exported as
    # individual columns (including the recently added cork-insulation field).
    ceiling,leakage,wall,cork = scenario.split('-')

    # The prototype is two levels above the run directory in the expected
    # hierarchy: <prototype>/<group>/<scenario>/<run directory>.
    prototype = run_dir.parent.parent.name
    m = re.search(r'_(?:EX|NC)_(.+)$', run_dir.name)
    run = m.group(1) if m else run_dir.name

    # The final underscore-delimited part is the climate zone; everything
    # before it is retained as the year/run description.
    year, climatezone = run.rsplit("_", 1)
    label = f"{prototype} {scenario} {run}"

    return label, year, climatezone, scenario, ceiling, leakage, wall, cork


# Discover simulation directories under each group in GardenStyle (for
# example, Baseline or Sealed and Insulated). A simulation directory is the
# directory that directly contains eplusTable.htm, not the group/scenario
# parent directory.
all_folders = []
for folder in Path("GardenStyle").iterdir():
    for subfolder in folder.iterdir():
        if subfolder.is_dir():
            all_folders.append(subfolder)


def process_results(sim_dir):
    """Parse one simulation directory into an export-ready record.

    Directories without an EnergyPlus HTML table are skipped; parser errors in
    present tables are allowed to surface instead of producing partial rows.
    """
    if not (sim_dir / "eplusTable.htm").exists():
        logger.info("Skipping %s because it does not contain an htm file.", sim_dir)
        return None
    logger.info("Processing %s...", sim_dir)
    result = HTMLResult.from_file(sim_dir / "eplusTable.htm")
    label,year,climatezone,scenario,ceiling,leakage,wall,cork = make_label(sim_dir)

    # These row/column positions refer to the EnergyPlus HTML table layout:
    # site energy is row 1, column 1 of "Site and Source Energy"; cooling is
    # row 2, column 1 and heating is row 1, column 2 of "End Uses".
    # EnergyPlus reports these source values in kBtu. Convert site and cooling
    # to kWh (1 kWh = 3.412 kBtu); heating is intentionally left in kBtu.
    site_energy = float(result.tablebyname("Site and Source Energy").rows[1][1])/3.412

    cooling_kwh = float(result.tablebyname("End Uses").rows[2][1])/3.412
    heating_kbtu = float(result.tablebyname("End Uses").rows[1][2])

    # Keep the keys stable for the Excel column names and the parsed metadata
    # alongside the energy metrics for filtering and comparison.
    result = {
        "label": label,
        "year": year,
        "climatezone": climatezone,
        "scenario": scenario,
        "ceiling R-value": ceiling,
        "leakage": leakage,
        "wall R-value": wall,
        "Cork Insulation": cork,
        "Total Site Energy [kwh]": site_energy,
        "Cooling Energy [kwh]": cooling_kwh,
        "Heating Energy [kbtu]": heating_kbtu
    }
    return result


if __name__ == "__main__":
    # Parsing is independent per directory, so distribute the work across a
    # process pool. map preserves the input ordering in the output records.
    with Pool(processes=64) as p:
        results = p.map(process_results, all_folders)

    # Remove only the skipped-directory sentinels. Do not use a truthiness
    # check, since valid result values can be zero.
    results = [r for r in results if r is not None]

    # Write a fresh summary workbook without the DataFrame's numeric index.
    pd.DataFrame(results).to_excel("Summary results from HTML tables.xlsx", index=False)
