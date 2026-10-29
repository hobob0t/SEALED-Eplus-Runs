import multiprocessing
import shutil
import signal
from pathlib import Path

from eppy.modeleditor import IDF

from utils import *

STOP_EVENT = multiprocessing.Event()
POOL = None

# Keep this IDD version aligned with the EnergyPlus version used for the IDFs.
IDD_PATH = Path("C:/EnergyPlusV23-1-0/Energy+.idd")
IDF.setiddname(str(IDD_PATH))


def prepare_idf(idf_path, weather_path, run_folder=None):
    """Update an IDF, keep its EPW beside it, and return the output folder.
    """

    OUTPUT_VARIABLES = (
        "Air System Total Heating Energy",
        "Air System Total Cooling Energy",
        "Zone Predicted Sensible Load to Heating Setpoint Heat Transfer Rate",
        "Zone Infiltration Sensible Heat Gain Rate",
        "Zone Infiltration Sensible Heat Loss Rate",
        "Zone Infiltration Latent Heat Gain Rate",
        "Zone Infiltration Latent Heat Loss Rate",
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
    model = make_better_ceiling(model)

    # Half Infiltration ACH
    model = halve_ACH(model)

    # Save a separate modified IDF; leave the source IDF untouched.
    output_idf_path = run_folder / idf_path.name
    model.saveas(str(output_idf_path))

    # Keep the matching weather file beside the modified model.
    output_weather_path = run_folder / weather_path.name
    if weather_path.resolve() != output_weather_path.resolve():
        shutil.copy2(weather_path, output_weather_path)

    model.run(output_directory=str(run_folder))

    return str(run_folder)


# Not called yet; to be used later to reduce infiltration by half.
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


def stop_all_processes():
    """Stop all worker processes and prevent new work from starting."""
    global POOL
    STOP_EVENT.set()
    if POOL is not None:
        POOL.terminate()
        POOL.join(timeout=10)
        POOL = None


def handle_stop_signal(signum, frame):
    print("Stopping EnergyPlus workers...")
    stop_all_processes()
    raise SystemExit(0)


def process_idf(idf_file):
    if STOP_EVENT.is_set():
        return None

    try:
        weather_file = find_epw_in_idf(idf_file)
        if STOP_EVENT.is_set():
            return None
        output_folder = prepare_idf(idf_file, weather_file)
        print(f"Saved {idf_file} and {weather_file} to {output_folder}")
        return output_folder
    except Exception as e:
        print(f"Error processing {idf_file}: {e}")
        return None


if __name__ == "__main__":
    signal.signal(signal.SIGINT, handle_stop_signal)
    signal.signal(signal.SIGTERM, handle_stop_signal)

    idf_files = sorted(Path(".").glob("*.idf"))
    if not idf_files:
        print("No .idf files found in the current directory.")
    else:
        workers = min(len(idf_files), max(1, multiprocessing.cpu_count() - 1))
        POOL = multiprocessing.Pool(processes=workers)
        try:
            POOL.map(process_idf, idf_files)
        except KeyboardInterrupt:
            print("Keyboard interrupt received; stopping workers...")
            stop_all_processes()
        finally:
            STOP_EVENT.clear()
            POOL = None
