from multiprocessing import Pool
import shutil
import os
from pathlib import Path
from eppy.modeleditor import IDF
from utils import *
import pickle

# Keep this IDD version aligned with the EnergyPlus version used for the IDFs.
IDD_PATH = Path("C:/EnergyPlusV23-1-0/Energy+.idd")
IDF.setiddname(str(IDD_PATH))


def prepare_idf(idf_path, weather_path, run_folder=None,better_ceilings=False, halve_infiltration=False):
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

    model = IDF(str(idf_path), str(weather_path))

    # Track existing output requests by key and variable name.
    existing_outputs = {
        (output.Key_Value.casefold(), output.Variable_Name.casefold())
        for output in model.idfobjects["OUTPUT:VARIABLE"]
    }

    # Key Value "*" reports every air system and the requested zone load metrics.
    for variable_name in OUTPUT_VARIABLES:
        output_key = ("*", variable_name.casefold())
        if output_key not in existing_outputs:
            model.newidfobject(
                "OUTPUT:VARIABLE",
                Key_Value="*",
                Variable_Name=variable_name,
                Reporting_Frequency="Timestep",
            )
            existing_outputs.add(output_key)

    # Reuse the unique timestamp object if present; otherwise add it.
    timestamp_controls = model.idfobjects["OUTPUTCONTROL:TIMESTAMP"]
    timestamp_control = (
        timestamp_controls[0]
        if timestamp_controls
        else model.newidfobject("OUTPUTCONTROL:TIMESTAMP")
    )
    timestamp_control.ISO_8601_Format = "Yes"  # timestamps as YYYY-MM-DDThh:mm:ss
    timestamp_control.Timestamp_at_Beginning_of_Interval = "Yes"  # stamp interval start, not end

    # Reuse the unique OutputControl:Files object if present and enable every output file (incl. CSV).
    file_controls = model.idfobjects["OUTPUTCONTROL:FILES"]
    file_control = (
        file_controls[0]
        if file_controls
        else model.newidfobject("OUTPUTCONTROL:FILES")
    )
    for field_name in file_control.fieldnames[1:]:  # skip the "key" field
        setattr(file_control, field_name, "Yes")

    # R38 Ceilings
    if better_ceilings:
        model = make_better_ceiling(model)

    # Half Infiltration ACH
    if halve_infiltration:
        model = halve_ACH(model)

    # Save a separate modified IDF; leave the source IDF untouched.
    output_idf_path = run_folder / idf_path.name
    model.saveas(str(output_idf_path))

    # Keep the matching weather file beside the modified model.
    output_weather_path = run_folder / weather_path.name
    if weather_path.resolve() != output_weather_path.resolve():
        shutil.copy2(weather_path, output_weather_path)

    # Uncomment to run the model immediately after preparing it.
    model.run(output_directory=str(run_folder))


def halve_ACH(model):
    # Halve ACH only for infiltration objects using the AirChanges/Hour method
    # whose referenced zone name contains "Unit".
    for infiltration in model.idfobjects["ZONEINFILTRATION:DESIGNFLOWRATE"]:
        zone_name = infiltration.Zone_or_ZoneList_or_Space_or_SpaceList_Name or ""
        calculation_method = (
            infiltration.Design_Flow_Rate_Calculation_Method or ""
        ).casefold()
        if "Unit" in zone_name and calculation_method == "airchanges/hour":
            infiltration.Air_Changes_per_Hour = infiltration.Air_Changes_per_Hour / 2
    return model

def make_better_ceiling(model):
    # Update the "Ceil_Consol_Layer" material properties if it exists.
    for material in model.idfobjects["MATERIAL"]:
        if material.Name.casefold() == "ceil_consol_layer":
            # For R38
            material.Conductivity = 0.020875089
    return model

def make_eplaunch_options(idf):
    """Make options for run, so that it runs like EPLaunch on Windows"""
    idfversion = idf.idfobjects['version'][0].Version_Identifier.split('.')
    idfversion.extend([0] * (3 - len(idfversion)))
    idfversionstr = '-'.join([str(item) for item in idfversion])
    fname = idf.idfname
    options = {
        'ep_version':idfversionstr, # runIDFs needs the version number
        'output_prefix':os.path.basename(fname).split('.')[0],
        'output_suffix':'C',
        'output_directory':os.path.dirname(fname),
        'readvars':True,
        'expandobjects':True
        }
    return options

def runs_list_baseline(idf_file):
    weather_file = find_epw_in_idf(idf_file)
    run_path = 'GardenStyle/Baseline/{}'.format(idf_file.stem)
    return prepare_idf(idf_file, weather_file,run_folder=run_path,better_ceilings=False,halve_infiltration=False)

def runs_list_sealed(idf_file):
    weather_file = find_epw_in_idf(idf_file)
    run_path = 'GardenStyle/Sealed and Insulated/{}'.format(idf_file.stem)
    return prepare_idf(idf_file, weather_file,run_folder=run_path,better_ceilings=True,halve_infiltration=True)

if __name__ == "__main__":
    idf_files = sorted(Path("GardenStyle/UnmodifiedIDF").glob("*.idf"))
    if not idf_files:
        print("No .idf files found in the current directory.")
    else:
        # Run all baselines
        with Pool(processes=40) as pool:
            # Map the function over the list of numbers in parallel
            pool.map(runs_list_baseline, idf_files)

        # Run all sealed and insulated
        with Pool(processes=40) as pool:
            # Map the function over the list of numbers in parallel
            pool.map(runs_list_sealed, idf_files)
