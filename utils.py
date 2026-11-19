import idfkit
import re
from pathlib import Path
import pandas as pd

# Search idf file for epw to be used
# it's embedded in the idf file as a comment, but we can parse it out
def find_epw_in_idf(idf_path):
    """Return the weather file path referenced in an IDF's comments.

    Example comment line:
        ! Weather                               CA_SACRAMENTO-EXECUTIVE-AP_724830S_CZ2022.epw

    The .epw files may live next to the IDF or in a sibling /Weather directory,
    so this resolves the referenced filename in both locations.
    """
    idf_path = Path(idf_path).resolve()
    text = idf_path.read_text(encoding="utf-8", errors="ignore")

    weather_file = None
    for line in text.splitlines():
        if "!" not in line:
            continue
        comment = line.split("!", 1)[1]
        if re.search(r"weather", comment, flags=re.IGNORECASE):
            match = re.search(r"([A-Za-z0-9_.-]+\.epw)", comment, flags=re.IGNORECASE)
            if match:
                weather_file = match.group(1)
                break

    if weather_file is None:
        # Fallback: if a weather file is referenced anywhere in a comment, use it.
        for line in text.splitlines():
            if "!" not in line:
                continue
            comment = line.split("!", 1)[1]
            match = re.search(r"([A-Za-z0-9_.-]+\.epw)", comment, flags=re.IGNORECASE)
            if match:
                weather_file = match.group(1)
                break

    if weather_file is None:
        raise ValueError(f"No weather file reference found in {idf_path}")

    search_roots = [
        idf_path.parent,
        idf_path.parent / "Weather",
        *[parent / "Weather" for parent in idf_path.parents],
    ]
    for root in search_roots:
        candidate = (root / weather_file).resolve()
        if candidate.exists():
            return candidate

    # If the path is explicit (e.g. already absolute or includes the folder name), return it.
    candidate = Path(weather_file)
    if candidate.is_absolute() and candidate.exists():
        return candidate.resolve()

    raise FileNotFoundError(
        f"Weather file '{weather_file}' was referenced in {idf_path}, but it was not found in the IDF folder or a sibling /Weather directory."
    )


def get_idf_epw_pairs(run_folder):
    """Return [(idf_path, epw_path), ...] for a run folder like 'GardenStyle/Baseline'."""
    root = Path(run_folder).resolve()
    if not root.exists():
        raise FileNotFoundError(f"Run folder not found: {root}")
    if not root.is_dir():
        raise NotADirectoryError(f"Run folder is not a directory: {root}")

    # Find all directories under root that contain at least one .idf or .epw.
    candidate_dirs = sorted(
        {p.parent for p in root.rglob("*.idf")} |
        {p.parent for p in root.rglob("*.epw")}
    )

    pairs = []
    for folder in candidate_dirs:
        idf_files = sorted(folder.glob("*.idf"))
        epw_files = sorted(folder.glob("*.epw"))

        if not idf_files and not epw_files:
            continue
        if len(idf_files) != 1 or len(epw_files) != 1:
            raise ValueError(
                f"Expected exactly one .idf and one .epw in {folder}, "
                f"found {len(idf_files)} .idf and {len(epw_files)} .epw."
            )

        pairs.append((idf_files[0], epw_files[0]))

    return pairs

# check ceil_consol_layer attributes
# IDD_PATH = Path("C:/EnergyPlusV23-1-0/Energy+.idd")
# IDF.setiddname(str(IDD_PATH))
# idf_files = sorted(Path(".").glob("*.idf"))
#
# ceiling_materials = []
#
# for idf_file in idf_files:
#     model = IDF(str(idf_file))
#     for material in model.idfobjects["MATERIAL"]:
#         if material.Name.casefold() == "ceil_consol_layer":
#             print(f"Found 'Ceil_Consol_Layer' in {idf_file}:")
#             print(f"  Thickness: {material.Thickness}")
#             print(f"  Conductivity: {material.Conductivity}")
#             print(f"  Density: {material.Density}")
#             print(f"  Specific Heat: {material.Specific_Heat}")
#
#             ceiling_materials.append({
#                 "idf": str(idf_file),
#                 "thickness": material.Thickness,
#                 "conductivity": material.Conductivity,
#                 "density": material.Density,
#                 "specific_heat": material.Specific_Heat
#             })

# Check Res_Ext_Wall construction attributes
# idf_files = sorted(Path("GardenStyle/UnmodifiedIDF").glob("*.idf"))
#
# wall_materials = []
#
# for idf_file in idf_files:
#     model = idfkit.load_idf(idf_file)
#     for construction in model["Construction"]:
#         if construction.name.casefold() == "res_ext_wall":
#             print(f"Found 'Res_Ext_Wall' in {idf_file}:")
#             temp_dict = {}
#             temp_dict["idf"] = str(idf_file)
#             for field_name in construction.fieldnames:
#                 field_value = construction[field_name]
#                 print(f"  {field_name}: {field_value}")
#                 temp_dict[field_name] = field_value
#             wall_materials.append(temp_dict)
#
# wall_constructions_df = pd.DataFrame(wall_materials)
#
# #Check wall_consol_layer material attributes
# idf_files = sorted(Path("GardenStyle/UnmodifiedIDF").glob("*.idf"))
#
# walls_list = []
#
# for idf_file in idf_files:
#     model = idfkit.load_idf(idf_file)
#     for material in model["Material"]:
#         if material.name.casefold() == "wall_consol_layer":
#             print(f"Found 'Wall_Consol_Layer' in {idf_file}:")
#             temp_dict = {}
#             temp_dict["idf"] = str(idf_file)
#             for field_name in material.fieldnames:
#                 field_value = material[field_name]
#                 print(f"  {field_name}: {field_value}")
#                 temp_dict[field_name] = field_value
#             walls_list.append(temp_dict)
#
# wall_materials_df = pd.DataFrame(walls_list)