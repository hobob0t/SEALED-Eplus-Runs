import os
import re
from html import unescape
import pandas as pd
from pathlib import Path


def make_label(path):
    p = Path(path)
    run_dir = p.parent                       # LRMF-Garden-Prototype_EX_pre-1975_14
    scenario = run_dir.parent.name           # "Seal and Insul"
    prototype = run_dir.parent.parent.name   # "GardenStyle"
    m = re.search(r'_(?:EX|NC)_(.+)$', run_dir.name)
    run = m.group(1) if m else run_dir.name
    year, climatezone = run.rsplit("_", 1)
    label = f"{prototype} {scenario} {run}"
    return label, year, climatezone, scenario

# search all subfolders recursively for eplusout.csv files and return a list of their paths
def get_all_result_files():
    result_files = []
    for root, dirs, files in os.walk("."):
        for file in files:
            if file.endswith("eplusout.csv"):
                result_files.append(os.path.join(root, file))

    # for each result file path, generate key value pairs where the key is
    # a human readable name that we can use for plot labels later
    result_file_info = []
    for result_file in result_files:
        label, year, climatezone, scenario = make_label(result_file)
        result_file_info.append((label, year, climatezone, scenario, result_file))
    return result_file_info

def load_data_from_csv(label, file_path):
    path = Path(file_path)
    df = pd.read_csv(path)
    df["label"] = label
    return df

def load_and_aggregate_columns(path):
    print(path)
    df = pd.read_csv(path)
    column_categories = (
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
    for category in column_categories:
        # first allocate a new column with the category name and fill it with zeros
        df[category] = 0
        # then iterate over all columns in the dataframe
        for col in df.columns:
            # if the category name is a substring of the column name, sum the values of that column into the new category column
            if category in col:
                if 'ATTIC' in col.upper():
                    pass
                else:
                    df[category] += df[col]

    return df[["Date/Time"] + list(column_categories)]

if __name__ == "__main__":
    result_file_info = get_all_result_files()
    rows = []
    for label, year, climatezone, scenario, file_path in result_file_info:
        temp_df = load_and_aggregate_columns(file_path)

        # watts to joules for 10 minute timesteps
        temp_df['Zone Predicted Sensible Load to Setpoint Heat Transfer Energy'] = temp_df['Zone Predicted Sensible Load to Setpoint Heat Transfer Rate'].abs()*600

        # all energy columns from joules to kWh
        # for col in temp_df.columns:
        #     if 'ENERGY' in col.upper():
        #         temp_df[col] = temp_df[col].abs() / 3600000

        # sum if numeric, else take first value (for non-numeric columns)
        temp_df = temp_df.agg(
            lambda col: col.sum() if pd.api.types.is_numeric_dtype(col) else col.iloc[0]
        )

        temp_df['label'] = label
        temp_df['vintage'] = year
        temp_df['climatezone'] = climatezone
        temp_df['scenario'] = scenario

        rows.append(temp_df)

pd.DataFrame(rows).to_excel("aggregated_results.xlsx", index=False)
