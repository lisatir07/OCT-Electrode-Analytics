"""Discover scans and derive repeat-group identities from their filenames."""

from pathlib import Path

GroupKey = tuple[str, str, str]
ScanKey = tuple[str, str, str, int]


def discover_csv_files(folder: Path) -> list[Path]:
    """Find CSV files directly inside the chosen sample folder."""
    if not folder.is_dir():
        raise ValueError(f"Sample folder does not exist: {folder}")
    return sorted(
        path for path in folder.iterdir()
        if path.is_file() and path.suffix.lower() == ".csv"
    )


def scan_key(filename: str, sample_id: str, electrode_type: str, number: int) -> ScanKey:
    """Return the sample, electrode, experiment, and repeat identity for a scan."""
    tokens = Path(filename).stem.split("_")
    # CSVReader uses the first matching metadata tokens. Keep everything else
    # verbatim so that date and condition differences survive normalization.
    electrode_index = next(i for i, token in enumerate(tokens) if token.upper() == electrode_type)
    sample_index = next(i for i, token in enumerate(tokens) if token.upper() == sample_id)
    repeat_index = next(i for i, token in enumerate(tokens) if token.upper() == "MEASUREMENT")
    metadata = {electrode_index, sample_index, repeat_index, repeat_index + 1}
    experiment = "_".join(token for i, token in enumerate(tokens) if i not in metadata)
    return sample_id, electrode_type, experiment, number
