"""Exercise the lab coordinate format without relying on research data."""

from pathlib import Path

import pytest

from csv_reader import CSVReader
from models import Point

FILENAME = "24_Nov_2026_Ref_Flat_V2_S22_Measurement_2.CSV"


def test_csv_parsing(tmp_path: Path) -> None:
    """Keep the source basename and map the export's Y column to Z."""
    path = tmp_path / FILENAME
    path.write_text("X1(mm); Y1(mm); Other\n" + "0.25; -2.75; ignored\n" * 11)
    scan = CSVReader().read(str(path))
    assert (scan.filename, scan.sample_id, scan.electrode_type, scan.measurement_number) == (
        FILENAME, "S22", "REF", 2,
    )
    assert scan.points == [Point(0.25, -2.75)] * 11


@pytest.mark.parametrize(("row", "message"), [
    ("0;bad\n", "numeric"),
    ("0;inf\n", "finite"),
    ("0;\n", "finite"),
])
def test_bad_coordinates(tmp_path: Path, row: str, message: str) -> None:
    """Reject invalid values before they can propagate into surface statistics."""
    path = tmp_path / FILENAME
    path.write_text("X1(mm);Y1(mm)\n" + row * 11)
    with pytest.raises(ValueError, match=message):
        CSVReader().read(str(path))


def test_point_count(tmp_path: Path) -> None:
    """Reject scans that do not match the electrode's expected surface sizes."""
    path = tmp_path / FILENAME
    path.write_text("X1(mm);Y1(mm)\n0;1\n")
    with pytest.raises(ValueError, match="Expected 11 points"):
        CSVReader().read(str(path))
