from multiprocessing import Pool
import shutil
import os
from pathlib import Path
from utils import *
import idfkit
from idfkit.simulation import simulate
import asyncio
from idfkit.simulation import async_simulate_batch, SimulationJob


def prepare_idf(idf_path, weather_path, run_folder=None, R_ceiling=None, halve_infiltration=False, ACH=None, R_wall=None):
    """Update an IDF, keep its EPW beside it, and return the output folder.
    """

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

    model = idfkit.load_idf(idf_path)

    # Key Value "*" reports every air system and the requested zone load metrics.
    for variable_name in OUTPUT_VARIABLES:
            model.add(
                "Output:Variable",
                variable_name=variable_name,
                key_value="*",
                reporting_frequency="Timestep",
            )

    # Set the timestamp format to ISO 8601 and report the timestamp at the beginning of the interval.
    # TODO: idfkit handles this weird. Check again later
    # model.add("Outputcontrol:Timestamp", ISO_8601_Format="Yes", Timestamp_at_Beginning_of_Interval="Yes")

    model.add('OutputControl:Files',output_csv='Yes')

    # Set ceiling insulation
    model = set_ceiling_consol_layer(model, R=R_ceiling)

    # Set infiltration
    model = set_infiltration(model, halve=halve_infiltration, fixed_ach=ACH)

    # Set wall insulation
    model = set_wall_consol_layer(model, R=R_wall)

    # OPTIONAL: Save a separate modified IDF; leave the source IDF untouched.
    # not needed if we use the SimulationJob with the correct output_dir set
    # output_idf_path = run_folder / idf_path.name
    # model.saveas(str(output_idf_path))

    # Keep the matching weather file beside the modified model.
    output_weather_path = run_folder / weather_path.name
    if weather_path.resolve() != output_weather_path.resolve():
        shutil.copy2(weather_path, output_weather_path)

    return SimulationJob(model=model,weather=str(output_weather_path), output_dir=str(run_folder))


def set_infiltration(model, halve=True, fixed_ach=None):

    for infiltration in model["ZoneInfiltration:DesignFlowRate"]:
        zone_name = infiltration['zone_or_zonelist_or_space_or_spacelist_name']
        if "Unit" in zone_name:
            print("Changing ACH for infiltration object in zone: ", zone_name)
            if halve:
                infiltration.air_changes_per_hour = infiltration.air_changes_per_hour / 2
                print("Infiltration ACH halved. New ACH: ", infiltration.air_changes_per_hour)
            if fixed_ach is not None:
                infiltration.air_changes_per_hour = fixed_ach
                print("Setting Infiltration ACH to fixed value. New ACH: ", infiltration.air_changes_per_hour)

    # Return isn't really necessary because it is passed by reference, but for consistency with the other functions, we will return the model.
    # You could also pass model.copy() to the function if you don't want to modify the original model.
    return model

def set_ceiling_consol_layer(model, R=None):
    if R is None:
        print("R Value for CEILING was not provided. Returning the model without changes.")
        return model

    if R == 0:
        # If R is 0, we will remove the insulation layer from the ceiling construction.
        print("R Value is 0. Removing insulation layer from the ceiling construction.")
        model.idfobjects["Construction"]['Res_Ext_Ceiling']['Outside Layer'] = 'Drywall_1/2in'
        model.idfobjects["Construction"]['Res_Ext_Ceiling']['Layer 2'] = ''
        return model

    thickness = 0.1397 # meters
    conductivity = thickness/(R/5.678) # 5.678 is the conversion factor from Btu/(h·ft²·°F) to W/(m·K)
    name = "R{}_Ceil_Consol_Layer".format(R)
    # make new material based on the existing "Ceil_Consol_Layer" material, but with updated properties
    model.add('Material', name=name, roughness="Rough", conductivity=conductivity, thickness=thickness, density=41.9286, specific_heat=776.25126)

    # Update the "Res_Ext_Ceiling" construction to use the new material.
    for field in model.idfobjects["Construction"]['Res_Ext_Ceiling'].fieldnames:
        if model.idfobjects["Construction"]['Res_Ext_Ceiling'][field] == 'ceil_consol_layer':
            print("setting exterior ceiling construction field {} to {}".format(field,name))
            print("calculated conductivity: ", conductivity)
            model.idfobjects["Construction"]['Res_Ext_Ceiling'][field] = name
    print("Updated exterior ceiling construction.")

    return model

def set_wall_consol_layer(model, R=None):
    if R is None:
        print("R Value for WALL was not provided. Returning the model without changes.")
        return model

    thickness = 0.0889 # meters
    conductivity = thickness/(R/5.678) # 5.678 is the conversion factor from Btu/(h·ft²·°F) to W/(m·K)
    name = "R{}_Wall_Consol_Layer".format(R)
    # make new material based on the existing "Wall_Consol_Layer" material, but with updated properties
    model.add('Material', name=name, roughness="Rough", conductivity=conductivity, thickness=thickness, density=120.801, specific_heat=1036.25775)

    # Update the "Res_Ext_Wall" construction to use the new material.
    for field in model.idfobjects["Construction"]['Res_Ext_Wall'].fieldnames:
        if model.idfobjects["Construction"]['Res_Ext_Wall'][field] == 'wall_consol_layer':
            print("setting exterior wall construction field {} to {}".format(field,name))
            print("calculated conductivity: ", conductivity)
            model.idfobjects["Construction"]['Res_Ext_Wall'][field] = name
    print("Updated exterior wall construction.")

    return model


def generate_single_run(idf_file, name=None, R_ceiling=None, halve_infiltration=False, ACH=None, R_wall=None):
    weather_file = find_epw_in_idf(idf_file)
    run_path = 'GardenStyle/{}/{}'.format(name,idf_file.stem)
    return prepare_idf(idf_file, weather_file,run_folder=run_path,R_ceiling=R_ceiling,halve_infiltration=halve_infiltration, ACH=ACH, R_wall=R_wall)

def generate_batch_of_runs(name=None, R_ceiling=None, halve_infiltration=False, ACH=None, R_wall=None):
    idf_files = sorted(Path("GardenStyle/UnmodifiedIDF").glob("*.idf"))
    if not idf_files:
        print("No .idf files found in the current directory.")
    else:
        jobs = []
        for file in idf_files:
            jobs.append(generate_single_run(file, name=name, R_ceiling=R_ceiling, halve_infiltration=halve_infiltration,
                                            ACH=ACH, R_wall=R_wall))
        return jobs

async def run_the_runs(jobs):
    batch = await async_simulate_batch(jobs, max_concurrent=64)
    print(f"Completed Baseline Models: {len(batch.succeeded)}/{len(batch)}")
    for i, result in enumerate(batch):
        print(f"  Job {i}: {'Success' if result.success else 'Failed'}")

if __name__ == "__main__":
    # uninsulated Wall assembly is R3.4. So just the consol layer is R2.26 (because the other layers are R1.14)
    # uninsulated Ceiling assembly is R2.1. So just the consol layer is R1.65 (because the other layers are R0.45)
    

    # run tuple: (name, R_ceiling, halve_infiltration, ACH, R_wall)
    runs = [
        ("CalBEM-CalBEM-CalBEM", None, False, None, None),
        ("R1.65-10ACH50-CalBEM", 1.65, False, 0.5, None),
        ("R19-10ACH50-CalBEM", 19, False, 0.5, None),
        ("R38-5ACH50-CalBEM", 38, False, 0.25, None),
        ("R38-HalfBEM-CalBEM", 38, True, None, None),

        ("R1.65-10ACH50-R2.26", 1.65, False, 0.5, 2.26),
        ("R1.65-10ACH50-R8", 1.65, False, 0.5, 8.0),
        ("R1.65-10ACH50-R11", 1.65, False, 0.5, 11.0),

        ("R19-10ACH50-R2.26", 19, False, 0.5, 2.26),
        ("R19-10ACH50-R8", 19, False, 0.5, 8.0),
        ("R19-10ACH50-R11", 19, False, 0.5, 11.0),

        ("R38-5ACH50-R2.26", 38, False, 0.25, 2.26),
        ("R38-5ACH50-R8", 38, False, 0.25, 8.0),
        ("R38-5ACH50-R11", 38, False, 0.25, 11.0),

        ("R38-HalfBEM-R2.26", 38, True, None, 2.26),
        ("R38-HalfBEM-R8", 38, True, None, 8.0),
        ("R38-HalfBEM-R11", 38, True, None, 11.0),

    ]
    jobs = []
    for name, R_ceiling, halve_infiltration, ACH, R_wall in runs:
        jobs.extend(generate_batch_of_runs(name=name,R_ceiling=R_ceiling,halve_infiltration=halve_infiltration, ACH=ACH, R_wall=R_wall))

    asyncio.run(run_the_runs(jobs))
