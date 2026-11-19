import idfkit
from idfkit.simulation.parsers.html import HTMLResult
from multiprocessing import Pool
import pandas as pd
from pathlib import Path
import re
import logging

logger = logging.getLogger(__name__)

def make_label(path):
    p = Path(path)
    run_dir = p                       # LRMF-Garden-Prototype_EX_pre-1975_14
    scenario = p.parent.name
    ceiling,leakage,wall = scenario.split('-')
    prototype = run_dir.parent.parent.name   # "GardenStyle"
    m = re.search(r'_(?:EX|NC)_(.+)$', run_dir.name)
    run = m.group(1) if m else run_dir.name
    year, climatezone = run.rsplit("_", 1)
    label = f"{prototype} {scenario} {run}"

    return label, year, climatezone, scenario, ceiling, leakage, wall


# get all simulation directories under GardenStyle/Baseline and GardenStyle/Sealed and Insulated
all_folders = []
for folder in Path("GardenStyle").iterdir():
    for subfolder in folder.iterdir():
        if subfolder.is_dir():
            all_folders.append(subfolder)

def process_results(sim_dir):
    if not (sim_dir / "eplusTable.htm").exists():
        logger.info("Skipping %s because it does not contain an htm file.", sim_dir)
        return None
    logger.info("Processing %s...", sim_dir)
    result = HTMLResult.from_file(sim_dir / "eplusTable.htm")
    label,year,climatezone,scenario,ceiling,leakage,wall = make_label(sim_dir)
    site_energy = float(result.tablebyname("Site and Source Energy").rows[1][1])/3.412

    cooling_kwh = float(result.tablebyname("End Uses").rows[2][1])/3.412
    heating_kbtu = float(result.tablebyname("End Uses").rows[1][2])

    result = {
        "label": label,
        "year": year,
        "climatezone": climatezone,
        "scenario": scenario,
        "ceiling R-value": ceiling,
        "leakage": leakage,
        "wall R-value": wall,
        "Total Site Energy [kwh]": site_energy,
        "Cooling Energy [kwh]": cooling_kwh,
        "Heating Energy [kbtu]": heating_kbtu
    }
    return result

if __name__ == "__main__":
    results = []
    with Pool(processes=16) as p:
        results = p.map(process_results, all_folders)

    # Filter out None values while keeping falsy values like 0 or False
    results = [r for r in results if r is not None]

    pd.DataFrame(results).to_excel("Summary results from HTML tables.xlsx", index=False)
