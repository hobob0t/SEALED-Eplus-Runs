import re
from pathlib import Path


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