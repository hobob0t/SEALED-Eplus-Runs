from multiprocessing import Pool
from pathlib import Path

from eppy.modeleditor import IDF


IDD_PATH = Path("C:/EnergyPlusV23-1-0/Energy+.idd")
IDF.setiddname(str(IDD_PATH))


def get_idf_epw_pairs(root_directory):
    """Find (idf, epw) pairs where both files are in the same folder."""
    root = Path(root_directory).resolve()
    if not root.exists():
        raise FileNotFoundError(f"Run directory not found: {root}")
    if not root.is_dir():
        raise NotADirectoryError(f"Run directory is not a directory: {root}")

    pairs = []
    for idf_path in sorted(root.rglob("*.idf")):
        epw_files = sorted(idf_path.parent.glob("*.epw"))
        if len(epw_files) != 1:
            raise ValueError(
                f"Expected exactly one .epw next to {idf_path}, found {len(epw_files)} in {idf_path.parent}."
            )
        pairs.append((idf_path, epw_files[0]))

    return pairs


def run_pair(idf_epw_pair):
    idf_path, epw_path = idf_epw_pair
    model = IDF(str(idf_path), str(epw_path))
    model.run(output_directory=str(idf_path.parent))


if __name__ == "__main__":
    run_directory = Path(r"GardenStyle\Seal and Insul")
    idf_epw_pairs = get_idf_epw_pairs(run_directory)

    if not idf_epw_pairs:
        print(f"No .idf files found under {run_directory}.")
    else:
        with Pool() as pool:
            pool.map(run_pair, idf_epw_pairs)