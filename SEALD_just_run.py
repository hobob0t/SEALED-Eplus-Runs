import ctypes
import os
from multiprocessing import Pool
from pathlib import Path

from eppy.modeleditor import IDF


IDD_PATH = Path("C:/EnergyPlusV23-1-0/Energy+.idd")
IDF.setiddname(str(IDD_PATH))


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def get_available_memory_gb():
    status = MEMORYSTATUSEX()
    status.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    success = ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
    if not success:
        raise OSError("Failed to query available physical memory from Windows.")
    return status.ullAvailPhys / (1024 ** 3)


def choose_worker_count(memory_per_run_gb=2.0, reserve_gb=4.0):
    if memory_per_run_gb <= 0:
        raise ValueError("memory_per_run_gb must be greater than 0.")
    if reserve_gb < 0:
        raise ValueError("reserve_gb must be non-negative.")

    cpu_limit = os.cpu_count() or 1
    available_gb = get_available_memory_gb()
    usable_gb = max(0.0, available_gb - reserve_gb)
    ram_limit = max(1, int(usable_gb // memory_per_run_gb))
    return max(1, min(cpu_limit, ram_limit))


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
    memory_per_run_gb = 0.5
    reserve_gb = 1.0
    idf_epw_pairs = get_idf_epw_pairs(run_directory)

    if not idf_epw_pairs:
        print(f"No .idf files found under {run_directory}.")
    else:
        workers = min(
            len(idf_epw_pairs),
            choose_worker_count(
                memory_per_run_gb=memory_per_run_gb,
                reserve_gb=reserve_gb,
            ),
        )
        with Pool(processes=workers) as pool:
            pool.map(run_pair, idf_epw_pairs)