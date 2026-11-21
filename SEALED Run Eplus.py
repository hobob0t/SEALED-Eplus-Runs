"""Prepare and run EnergyPlus simulations for the GardenStyle IDF models.

Each run can vary ceiling insulation, wall insulation, and infiltration.
The output folders are grouped by scenario name and then by source IDF name.
"""

from multiprocessing import Pool
import shutil
import os
from pathlib import Path
from utils import *
import idfkit
from idfkit.simulation import simulate
import asyncio
from idfkit.simulation import async_simulate_batch, SimulationJob
import logging

# Keep progress and model-configuration messages visible during long batches.
logging.basicConfig(level=logging.DEBUG, format="%(asctime)s [%(levelname)s] %(message)s")

logger = logging.getLogger(__name__)


def prepare_idf(idf_path, weather_path, run_folder=None, R_ceiling=None, halve_infiltration=False, ACH=None, R_wall=None,R_cork=None):
    """Configure one model and package it as a simulation job.

    The source IDF is loaded into memory and modified for this run; it is not
    overwritten. The weather file is copied into the run directory so the job
    has its input files together.

    ``R_ceiling`` and ``R_wall`` set the added insulation layers. Infiltration
    can either be halved or set to ``ACH`` for zones whose names contain
    "Unit". If an insulation R-value is ``None``, that construction is left
    unchanged.
    """

    # Request timestep output for the energy, infiltration, and comfort metrics
    # used by the downstream result-processing scripts.
    OUTPUT_VARIABLES = (
        "Air System Total Heating Energy",
        "Air System Total Cooling Energy",
        "Cooling Coil Latent Cooling Energy",
        "Cooling Coil Total Cooling Energy",
        "Heating Coil Heating Energy",
        'Air System Electricity Energy',
        'Air System NaturalGas Energy',
        'Infiltration Mass',
        'Zone Predicted Sensible Load to Setpoint Heat Transfer Rate',
        'Zone Heating Setpoint Not Met Time',
        'Zone Cooling Setpoint Not Met Time'
    )

    idf_path = Path(idf_path)
    weather_path = Path(weather_path).resolve()
    run_folder = Path(run_folder) if run_folder else Path(idf_path.stem)
    run_folder.mkdir(parents=True, exist_ok=True)

    # Add report requests and apply this scenario's building changes in memory.
    model = idfkit.load_idf(idf_path)

    # Key value "*" asks EnergyPlus to report each matching object, rather than
    # limiting the request to a single named system or zone.
    for variable_name in OUTPUT_VARIABLES:
            model.add(
                "Output:Variable",
                variable_name=variable_name,
                key_value="*",
                reporting_frequency="Timestep",
            )

    # Timestamp formatting is currently left at the IDF's default because
    # idfkit's handling of this setting needs further investigation.
    # model.add("Outputcontrol:Timestamp", ISO_8601_Format="Yes", Timestamp_at_Beginning_of_Interval="Yes")

    # Request the CSV time-series output consumed by load_csv_results.py.
    model.add('OutputControl:Files',output_csv='Yes')

    # Apply optional envelope and infiltration changes. Each helper returns
    # the same modified model to keep the setup pipeline explicit.
    model = set_ceiling_consol_layer(model, R=R_ceiling)
    model = set_infiltration(model, halve=halve_infiltration, fixed_ach=ACH)
    model = set_wall_consol_layer(model, R=R_wall)
    model = set_cork_wall_layer(model, R=R_cork)

    # The simulation job receives the in-memory model, so a separate modified
    # IDF file is not required. The original source file remains untouched.
    # output_idf_path = run_folder / idf_path.name
    # model.saveas(str(output_idf_path))

    # Keep the weather input beside the run output. Avoid copying when the
    # source and destination resolve to the same file.
    output_weather_path = run_folder / weather_path.name
    if weather_path.resolve() != output_weather_path.resolve():
        shutil.copy2(weather_path, output_weather_path)

    # SimulationJob carries the in-memory model, weather input, and output
    # destination to idfkit's batch simulator.
    return SimulationJob(model=model,weather=str(output_weather_path), output_dir=str(run_folder))


def set_infiltration(model, halve=True, fixed_ach=None):
    """Adjust infiltration for residential-unit zones in the model.

    When both options are supplied, the fixed ACH is applied after halving and
    therefore determines the final value.
    """
    for infiltration in model["ZoneInfiltration:DesignFlowRate"]:
        zone_name = infiltration['zone_or_zonelist_or_space_or_spacelist_name']
        # Restrict the scenario change to unit zones; shared and other zones
        # retain their original infiltration settings.
        if "Unit" in zone_name:
            logger.info("Changing ACH for infiltration object in zone: %s", zone_name)
            if halve:
                infiltration.air_changes_per_hour = infiltration.air_changes_per_hour / 2
                logger.info("Infiltration ACH halved. New ACH: %s", infiltration.air_changes_per_hour)
            if fixed_ach is not None:
                infiltration.air_changes_per_hour = fixed_ach
                logger.info("Setting Infiltration ACH to fixed value. New ACH: %s", infiltration.air_changes_per_hour)

    # Return isn't really necessary because it is passed by reference, but for consistency with the other functions, we will return the model.
    # You could also pass model.copy() to the function if you don't want to modify the original model.
    return model

def set_cork_wall_layer(model, R=None):
    """Set the wall's cork insulation layer to the requested R-value.

    As with the ceiling helper, ``None`` leaves the model unchanged and the
    material conductivity is calculated from the requested imperial R-value.
    """
    if R is None:
        logger.info("R Value for Cork Insulation was not provided. Returning the model without changes.")
        return model

    conductivity = 0.037655666 # W/m-K; conductivity of cork insulation layer
    thickness = R*conductivity/5.678 # meters; thickness of the wall layer being replaced
    name = "R{}_Wall_Cork_Layer".format(R)
    # Preserve the baseline wall layer's density and specific heat while
    # creating a material with the requested thermal resistance.
    model.add('Material', name=name, roughness="Rough", conductivity=conductivity, thickness=thickness, density=252, specific_heat=974)

    # get the existing construction
    layers = model.idfobjects["Construction"]['Res_Ext_Wall'].fieldvalues
    # insert cork at the second position (outside layer, the name is the first field)
    layers.insert(1, name)
    #delete the last element so the list length remains the same as before
    layers.pop()
    # update the construction with the new layers
    for field, value in zip(model.idfobjects["Construction"]['Res_Ext_Wall'].fieldnames, layers):
        model.idfobjects["Construction"]['Res_Ext_Wall'][field] = value
        logger.info("Updated exterior wall construction field %s to %s", field, value)

    return model

def set_ceiling_consol_layer(model, R=None):
    """Set the ceiling's added insulation layer to the requested R-value.

    R-values are supplied in the customary imperial units. The new material
    uses the existing layer thickness and converts that R-value to SI
    conductivity for EnergyPlus.
    """
    if R is None:
        # None means "do not change this construction"; zero is handled below
        # as an explicit request to remove the added insulation layer.
        logger.info("R Value for CEILING was not provided. Returning the model without changes.")
        return model

    thickness = 0.1397 # meters; thickness of the ceiling layer being replaced
    # 5.678 converts imperial R-value to SI R-value; EnergyPlus material
    # conductivity is thickness divided by SI thermal resistance.
    conductivity = thickness/(R/5.678)
    name = "R{}_Ceil_Consol_Layer".format(R)
    # Use the calibrated properties of the original layer, changing its name
    # and conductivity to represent the requested R-value.
    model.add('Material', name=name, roughness="Rough", conductivity=conductivity, thickness=thickness, density=41.9286, specific_heat=776.25126)

    # Point the ceiling construction at the new material wherever it currently
    # references the baseline insulation layer.
    for field in model.idfobjects["Construction"]['Res_Ext_Ceiling'].fieldnames:
        if model.idfobjects["Construction"]['Res_Ext_Ceiling'][field] == 'ceil_consol_layer':
            logger.info("setting exterior ceiling construction field %s to %s", field, name)
            logger.info("calculated conductivity: %s", conductivity)
            model.idfobjects["Construction"]['Res_Ext_Ceiling'][field] = name
            logger.info("Updated exterior ceiling construction.")

    return model

def set_wall_consol_layer(model, R=None):
    """Set the wall's added insulation layer to the requested R-value.

    As with the ceiling helper, ``None`` leaves the model unchanged and the
    material conductivity is calculated from the requested imperial R-value.
    """
    if R is None:
        logger.info("R Value for WALL was not provided. Returning the model without changes.")
        return model

    thickness = 0.0889 # meters; thickness of the wall layer being replaced
    # Convert the requested R-value to SI units before deriving conductivity.
    conductivity = thickness/(R/5.678)
    name = "R{}_Wall_Consol_Layer".format(R)
    # Preserve the baseline wall layer's density and specific heat while
    # creating a material with the requested thermal resistance.
    model.add('Material', name=name, roughness="Rough", conductivity=conductivity, thickness=thickness, density=120.801, specific_heat=1036.25775)

    # Replace the baseline insulation reference in the exterior-wall assembly.
    for field in model.idfobjects["Construction"]['Res_Ext_Wall'].fieldnames:
        if model.idfobjects["Construction"]['Res_Ext_Wall'][field] == 'wall_consol_layer':
            logger.info("setting exterior wall construction field %s to %s", field, name)
            logger.info("calculated conductivity: %s", conductivity)
            model.idfobjects["Construction"]['Res_Ext_Wall'][field] = name
            logger.info("Updated exterior wall construction.")

    return model


def generate_single_run(idf_file, name=None, R_ceiling=None, halve_infiltration=False, ACH=None, R_wall=None,R_cork=None):
    """Build the simulation job for one source IDF and scenario."""
    # The EPW filename is referenced in the IDF comments; the helper resolves
    # that reference to the actual weather-file location.
    weather_file = find_epw_in_idf(idf_file)
    # Separate each source model under the selected scenario's output folder.
    run_path = 'GardenStyle/{}/{}'.format(name,idf_file.stem)
    return prepare_idf(idf_file, weather_file,run_folder=run_path,R_ceiling=R_ceiling,halve_infiltration=halve_infiltration, ACH=ACH, R_wall=R_wall,R_cork=R_cork)

def generate_batch_of_runs(name=None, R_ceiling=None, halve_infiltration=False, ACH=None, R_wall=None,R_cork=None):
    """Create one simulation job per source IDF for a single scenario."""
    # Sorting makes the job list and subsequent result order reproducible.
    idf_files = sorted(Path("GardenStyle/UnmodifiedIDF").glob("*.idf"))
    if not idf_files:
        logger.error("No .idf files found in the current directory.")
    else:
        # Build jobs before running them; the caller combines jobs from each
        # scenario and submits the full collection to the async simulator.
        jobs = []
        for file in idf_files:
            jobs.append(generate_single_run(file, name=name, R_ceiling=R_ceiling, halve_infiltration=halve_infiltration,
                                            ACH=ACH, R_wall=R_wall,R_cork=R_cork))

            # If you want to limit the number of jobs for testing purposes, you can uncomment the following line:
            # break
        return jobs

async def run_the_runs(jobs):
    """Run all prepared jobs concurrently and log a per-job outcome summary."""
    # The simulator controls execution concurrency; this function gathers the
    # batch result after all submitted jobs have completed.
    batch = await async_simulate_batch(jobs, max_concurrent=64)
    logger.info("Completed Baseline Models: %s/%s", len(batch.succeeded), len(batch))
    for i, result in enumerate(batch):
        logger.info("  Job %s: %s", i, 'Success' if result.success else 'Failed')

if __name__ == "__main__":
    # The baseline assemblies already provide R3.4 at the wall (R1.14 outside
    # the console layer) and R2.1 at the ceiling (R0.45 outside the console
    # layer). Scenario R-values below specify only the console layer.

    # Each tuple defines one scenario:
    # (scenario folder name, ceiling R-value, halve infiltration, fixed ACH,
    # wall R-value, cork R-value). Use None to leave an insulation type unchanged.
    runs = [
        # Baselines and ceiling/infiltration-only scenarios.
        ("CalBEM-CalBEM-CalBEM-NoCork", None, False, None, None,None),
        ("R1.65-10ACH50-CalBEM-NoCork", 1.65, False, 0.5, None,None),
        ("R19-10ACH50-CalBEM-NoCork", 19, False, 0.5, None,None),
        ("R38-5ACH50-CalBEM-NoCork", 38, False, 0.25, None,None),
        ("R38-HalfBEM-CalBEM-NoCork", 38, True, None, None,None),

        # Scenarios that also change wall insulation.
        ("R1.65-10ACH50-R2.26-NoCork", 1.65, False, 0.5, 2.26,None),
        ("R1.65-10ACH50-R8-NoCork", 1.65, False, 0.5, 8.0,None),
        ("R1.65-10ACH50-R11-NoCork", 1.65, False, 0.5, 11.0,None),

        ("R19-10ACH50-R2.26-NoCork", 19, False, 0.5, 2.26,None),
        ("R19-10ACH50-R8-NoCork", 19, False, 0.5, 8.0,None),
        ("R19-10ACH50-R11-NoCork", 19, False, 0.5, 11.0,None),

        ("R38-5ACH50-R2.26-NoCork", 38, False, 0.25, 2.26,None),
        ("R38-5ACH50-R8-NoCork", 38, False, 0.25, 8.0,None),
        ("R38-5ACH50-R11-NoCork", 38, False, 0.25, 11.0,None),

        ("R38-HalfBEM-R2.26-NoCork", 38, True, None, 2.26,None),
        ("R38-HalfBEM-R8-NoCork", 38, True, None, 8.0,None),
        ("R38-HalfBEM-R11-NoCork", 38, True, None, 11.0,None),

        # Scenarios that also change wall cork insulation.
        ("CalBEM-CalBEM-CalBEM-Corked", None, False, None, None, 7.66),
        ("R1.65-10ACH50-CalBEM-Corked", 1.65, False, 0.5, None, 7.66),
        ("R19-10ACH50-CalBEM-Corked", 19, False, 0.5, None, 7.66),
        ("R38-5ACH50-CalBEM-Corked", 38, False, 0.25, None, 7.66),
        ("R38-HalfBEM-CalBEM-Corked", 38, True, None, None, 7.66),

        ("R1.65-10ACH50-R2.26-Corked", 1.65, False, 0.5, 2.26, 7.66),
        ("R1.65-10ACH50-R8-Corked", 1.65, False, 0.5, 8.0, 7.66),
        ("R1.65-10ACH50-R11-Corked", 1.65, False, 0.5, 11.0, 7.66),

        ("R19-10ACH50-R2.26-Corked", 19, False, 0.5, 2.26, 7.66),
        ("R19-10ACH50-R8-Corked", 19, False, 0.5, 8.0, 7.66),
        ("R19-10ACH50-R11-Corked", 19, False, 0.5, 11.0, 7.66),

        ("R38-5ACH50-R2.26-Corked", 38, False, 0.25, 2.26, 7.66),
        ("R38-5ACH50-R8-Corked", 38, False, 0.25, 8.0, 7.66),
        ("R38-5ACH50-R11-Corked", 38, False, 0.25, 11.0, 7.66),

        ("R38-HalfBEM-R2.26-Corked", 38, True, None, 2.26, 7.66),
        ("R38-HalfBEM-R8-Corked", 38, True, None, 8.0, 7.66),
        ("R38-HalfBEM-R11-Corked", 38, True, None, 11.0, 7.66),

    ]
    jobs = []
    # Generate every scenario's jobs first so the simulator can run the
    # combined batch with its configured concurrency limit.
    for name, R_ceiling, halve_infiltration, ACH, R_wall, R_cork in runs:
        jobs.extend(generate_batch_of_runs(name=name,R_ceiling=R_ceiling,halve_infiltration=halve_infiltration, ACH=ACH, R_wall=R_wall, R_cork=R_cork))

    # asyncio drives idfkit's asynchronous batch simulation from this script.
    asyncio.run(run_the_runs(jobs))
