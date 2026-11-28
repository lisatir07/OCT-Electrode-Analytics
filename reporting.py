"""Build and update the lab's three-sheet Excel report with openpyxl."""

from collections import defaultdict
from collections.abc import Callable
from pathlib import Path
from statistics import mean, stdev
from tempfile import TemporaryDirectory

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from openpyxl.worksheet.worksheet import Worksheet

from file_manager import GroupKey, ScanKey, scan_key
from models import MeasurementResult

MEASUREMENTS = (
    "Original CSV Filename", "Sample ID", "Electrode Type", "Measurement Number",
    "AVG1 (mm)", "STD1 (mm)", "AVG2 (mm)", "STD2 (mm)", "AVG3 (mm)", "STD3 (mm)",
    "Thickness 1 (mm)", "Thickness 2 (mm)", "Thickness 3 (mm)",
)
SUMMARY = (
    "Sample ID", "Electrode Type", "Filename Group", "Thickness Type",
    "Measurement 1 (mm)", "Measurement 2 (mm)", "Measurement 3 (mm)",
    "Mean Thickness (mm)", "Sample STD (mm)", "Scan Count",
)
RAW = (*MEASUREMENTS[:4], "Point Number", "X (mm)", "Z (mm)")
LAYOUT = {"Measurements": MEASUREMENTS, "Sample Summary": SUMMARY, "Raw Coordinates": RAW}
EXPECTED_REPEATS = (1, 2, 3)
ELECTRODE_ORDER = {"REF": 0, "PURE": 1, "ISM": 2}
RESULT_FORMAT = "0.000000"

ScanRow = tuple[str | int | float | None, ...]


def prepare_sheet(sheet: Worksheet, headers: tuple[str, ...]) -> None:
    """Write the workbook schema and make it readable in Excel."""
    sheet.append(headers)
    sheet.freeze_panes = "A2"
    for cell in sheet[1]:
        cell.font = Font(bold=True)
        sheet.column_dimensions[cell.column_letter].width = max(14, len(cell.value) + 3)


def scan_sort_key(key: ScanKey) -> tuple[str, int, str, int]:
    """Sort by sample, lab electrode order, experiment, and repeat number."""
    sample, electrode, experiment, number = key
    return sample, ELECTRODE_ORDER[electrode], experiment, number


class Report:
    """Track distinct scans and recompute the workbook summary across imports."""

    def __init__(self, path: Path, *, create: bool) -> None:
        """Open a Version 1 workbook or initialize an empty report in memory."""
        self.path = path.resolve()
        self.create = create
        if path.suffix.lower() != ".xlsx" or self.path.suffix.lower() != ".xlsx":
            raise ValueError("Include the .xlsx extension in the workbook path.")
        if create:
            if self.path.exists() or path.is_symlink():
                raise FileExistsError(f"Workbook already exists: {path}")
            # Missing folders can be created on save, but an ancestor file blocks the path.
            ancestor = next(parent for parent in self.path.parents if parent.exists())
            if not ancestor.is_dir():
                raise NotADirectoryError(f"Workbook parent is not a folder: {ancestor}")
            self.workbook = Workbook()
            self.workbook.remove(self.workbook.active)
            for name, headers in LAYOUT.items():
                prepare_sheet(self.workbook.create_sheet(name), headers)
        else:
            self.workbook = load_workbook(self.path)
            self.validate_layout()

        self.rows: dict[ScanKey, ScanRow] = {}
        for values in self.workbook["Measurements"].iter_rows(min_row=2, values_only=True):
            if all(value is None for value in values):
                continue
            key = scan_key(*values[:4])
            if key in self.rows:
                raise ValueError(f"Workbook already contains conflicting scans for {values[0]}.")
            self.rows[key] = values

    def validate_layout(self) -> None:
        """Reject older or incompatible workbooks before any changes can be saved."""
        if ("Measurements" in self.workbook and
                any(cell.value == "Thickness Graph" for cell in self.workbook["Measurements"][1])):
            raise ValueError(
                "This workbook uses the previous graph-enabled layout. Choose a new Version 1 "
                "workbook or another compatible workbook. Migration requires separate approval."
            )
        if self.workbook.sheetnames != list(LAYOUT):
            raise ValueError("Choose a Version 1 workbook with the three expected worksheets in order.")
        actual = {name: tuple(cell.value for cell in self.workbook[name][1]) for name in LAYOUT}
        if any(isinstance(value, str) and value.casefold().endswith("(μm)")
               for name in ("Measurements", "Sample Summary") for value in actual[name]):
            raise ValueError(
                "This workbook uses micrometres (µm). Create a new millimetre (mm) workbook "
                "and reimport the original CSV files."
            )
        for name, headers in LAYOUT.items():
            if actual[name] != headers:
                raise ValueError(f"Workbook does not have the Version 1 {name} layout.")

    def has_scan(self, key: ScanKey) -> bool:
        """Check whether this repeat already exists in this workbook or import."""
        return key in self.rows

    def add_scan(self, result: MeasurementResult) -> None:
        """Queue one scan and append its original coordinates in point order."""
        scan = result.measurement
        identity = (scan.filename, scan.sample_id, scan.electrode_type, scan.measurement_number)
        key = scan_key(*identity)
        if self.has_scan(key):
            raise ValueError(f"Repeat already exists: {scan.filename}")
        statistics = (
            result.avg1, result.std1, result.avg2, result.std2, result.avg3, result.std3,
            result.thickness1, result.thickness2, result.thickness3,
        )
        raw = self.workbook["Raw Coordinates"]
        for number, point in enumerate(scan.points, start=1):
            raw.append((*identity, number, point.x, point.z))
            raw.cell(raw.max_row, 1).data_type = "s"
        self.rows[key] = (*identity, *statistics)

    def repeat_groups(self) -> dict[GroupKey, dict[int, ScanRow]]:
        """Return every stored group and its rows keyed by actual repeat number."""
        groups: dict[GroupKey, dict[int, ScanRow]] = defaultdict(dict)
        for key in sorted(self.rows, key=scan_sort_key):
            groups[key[:3]][key[3]] = self.rows[key]
        return dict(groups)

    def rebuild_sheets(self) -> None:
        """Sort scans and recalculate the summary from all stored thicknesses."""
        measurements = self.workbook["Measurements"]
        summary = self.workbook["Sample Summary"]
        measurements.delete_rows(2, measurements.max_row - 1)
        summary.delete_rows(2, summary.max_row - 1)

        for group, scans in self.repeat_groups().items():
            for values in scans.values():
                measurements.append(values)
                row = measurements[measurements.max_row]
                row[0].data_type = "s"
                for cell in row[4:]:
                    # Excel controls display precision without rounding the stored result.
                    cell.number_format = RESULT_FORMAT
            self.append_summary(summary, group, scans)

        for name in LAYOUT:
            sheet = self.workbook[name]
            sheet.auto_filter.ref = sheet.dimensions
        measurements.column_dimensions["A"].width = 52
        self.workbook["Raw Coordinates"].column_dimensions["A"].width = 52
        summary.column_dimensions["C"].width = 34
        summary.column_dimensions["J"].width = 23

    def append_summary(self, sheet: Worksheet, group: GroupKey, scans: dict[int, ScanRow]) -> None:
        """Write one summary row per applicable thickness and flag unexpected repeats."""
        review = bool(scans.keys() - EXPECTED_REPEATS)
        types = ("T1", "T2", "T3") if group[1] == "ISM" else ("T1",)
        for column, thickness_type in enumerate(types, start=10):
            repeats = tuple(scans[number][column] if number in scans else None
                            for number in EXPECTED_REPEATS)
            available = [value for value in repeats if value is not None]
            # Unexpected repeats remain in Measurements. Withhold aggregates
            # until review because the three summary slots cannot show them.
            average = mean(available) if available and not review else None
            deviation = stdev(available) if len(available) >= 2 and not review else None
            sheet.append((*group, thickness_type, *repeats, average, deviation, len(scans)))
            row = sheet[sheet.max_row]
            row[2].data_type = "s"
            for cell in row[4:9]:
                cell.number_format = RESULT_FORMAT
            if review:
                row[9].number_format = '0" (review required)"'
            elif len(scans) < len(EXPECTED_REPEATS):
                row[9].number_format = '0" of 3 (incomplete)"'

    def save(self, *, before_write: Callable[[], None] | None = None) -> None:
        """Rebuild and publish atomically, optionally notifying just before writing."""
        self.rebuild_sheets()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Stage in the destination filesystem so publication is atomic.
        with TemporaryDirectory(dir=self.path.parent) as directory:
            staged = Path(directory) / self.path.name
            if before_write is not None:
                before_write()
            self.workbook.save(staged)
            if self.create:
                self.path.hardlink_to(staged)
                self.create = False
            else:
                staged.replace(self.path)
