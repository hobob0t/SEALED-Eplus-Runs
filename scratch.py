import idfkit
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# moving from eppy to idfkit. This is just a scratch file to test the new library.

if __name__ == "__main__":
    idf_files = sorted(Path("GardenStyle/UnmodifiedIDF").glob("*.idf"))
    if not idf_files:
        logger.info("No .idf files found in the current directory.")

    model = idfkit.load_idf(idf_files[0])


def halve_ACH(model):
    # Halve ACH only for infiltration objects using the AirChanges/Hour method
    # whose referenced zone name contains "Unit".
    for infiltration in model["ZoneInfiltration:DesignFlowRate"]:
        zone_name = infiltration['zone_or_zonelist_or_space_or_spacelist_name']
        if "Unit" in zone_name:
            logger.info("Changing ACH for infiltration object in zone: %s", zone_name)
            infiltration.air_changes_per_hour = infiltration.air_changes_per_hour / 2
            logger.info("New ACH: %s", infiltration.air_changes_per_hour)

    # Return isn't really necessary because it is passed by reference, but for consistency with the other functions, we will return the model.
    # You could also pass model.copy() to the function if you don't want to modify the original model.
    return model

def make_better_ceiling(model):

    # make new material based on the existing "Ceil_Consol_Layer" material, but with updated properties
    model.add('Material', name="R38_Ceil_Consol_Layer", roughness="Rough", conductivity=0.020875089, thickness=0.1397, density=41.9286, specific_heat=776.25126)

    # Update the "Res_Ext_Ceiling" construction to use the new material.
    for field in model.idfobjects["Construction"]['Res_Ext_Ceiling'].fieldnames:
        if model.idfobjects["Construction"]['Res_Ext_Ceiling'][field] == 'ceil_consol_layer':
            model.idfobjects["Construction"]['Res_Ext_Ceiling'][field] = 'R38_Ceil_Consol_Layer'

    return model
