"""Verify Version 1 workbook content and terminal workflows with synthetic scans."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook

import main
from analysis import analyze_measurement
from models import Measurement, Point
from reporting import Report

HEADERS = {
    "Measurements": (
        "Original CSV Filename", "Sample ID", "Electrode Type", "Measurement Number",
        "AVG1 (mm)", "STD1 (mm)", "AVG2 (mm)", "STD2 (mm)", "AVG3 (mm)", "STD3 (mm)",
        "Thickness 1 (mm)", "Thickness 2 (mm)", "Thickness 3 (mm)",
    ),
    "Sample Summary": (
        "Sample ID", "Electrode Type", "Filename Group", "Thickness Type",
        "Measurement 1 (mm)", "Measurement 2 (mm)", "Measurement 3 (mm)",
        "Mean Thickness (mm)", "Sample STD (mm)", "Scan Count",
    ),
    "Raw Coordinates": (
        "Original CSV Filename", "Sample ID", "Electrode Type", "Measurement Number",
        "Point Number", "X (mm)", "Z (mm)",
    ),
}


def add_scan(report: Report, electrode: str, repeat: int, shift: float = 0,
             condition: str = "Flat", date: int = 24) -> str:
    """Queue one synthetic scan with known surface heights and ordered coordinates."""
    filename = f"{date}_Nov_2026_{electrode.title()}_{condition}_S1_Measurement_{repeat}.CSV"
    depths = [0.1 + shift] * 5 + [0.5] * 6
    if electrode == "ISM":
        depths += [0.2 + shift / 2] * 5
    points = [Point(0.123456789012345 + i, z) for i, z in enumerate(depths)]
    report.add_scan(analyze_measurement(Measurement(filename, "S1", electrode, repeat, points)))
    return filename


def test_workbook_round_trip(tmp_path: Path) -> None:
    """Verify the schema, ordering, scientific values, and an append to a saved workbook."""
    path = tmp_path / "master.xlsx"
    report = Report(path, create=True)
    ism = add_scan(report, "ISM", 2, 0.04)
    pure = add_scan(report, "PURE", 1)
    ref = add_scan(report, "REF", 2)
    report.save()

    saved = load_workbook(path)
    assert saved.sheetnames == list(HEADERS)
    for name, headers in HEADERS.items():
        sheet = saved[name]
        assert tuple(cell.value for cell in sheet[1]) == headers
        assert sheet.max_column == len(headers)
        assert sheet.freeze_panes == "A2"
        assert sheet.auto_filter.ref == sheet.dimensions
        assert all(cell.font.bold for cell in sheet[1])
        assert not any(cell.hyperlink for row in sheet for cell in row)

    measured = list(saved["Measurements"].values)
    assert [row[0] for row in measured[1:]] == [ref, pure, ism]
    for row in measured[1:3]:
        assert row[4:8] == pytest.approx((0.1, 0, 0.5, 0))
        assert row[8:10] == (None, None)
        assert row[10] == pytest.approx(0.4)
        assert row[11:13] == (None, None)
    assert measured[3][4:] == pytest.approx((0.14, 0, 0.5, 0, 0.22, 0, 0.36, 0.28, 0.08))
    assert saved["Measurements"]["K4"].number_format == "0.000000"
    summary = saved["Sample Summary"]
    assert tuple(cell.value for cell in summary[2][4:]) == (None, 0.4, None, 0.4, None, 1)
    assert "incomplete" in summary["J2"].number_format
    raw = list(saved["Raw Coordinates"].values)[1:]
    assert len(raw) == 38
    for offset, filename, electrode, repeat, length in (
        (0, ism, "ISM", 2, 16), (16, pure, "PURE", 1, 11), (27, ref, "REF", 2, 11),
    ):
        rows = raw[offset:offset + length]
        assert [row[:5] for row in rows] == [
            (filename, "S1", electrode, repeat, number) for number in range(1, length + 1)
        ]
        assert [row[5] for row in rows] == pytest.approx(
            [0.123456789012345 + i for i in range(length)], rel=1e-15
        )
    assert [row[6] for row in raw[:16]] == pytest.approx([0.14] * 5 + [0.5] * 6 + [0.22] * 5)

    report = Report(path, create=False)
    with pytest.raises(ValueError, match="already exists"):
        add_scan(report, "ISM", 2, 0.04)
    add_scan(report, "ISM", 1)
    add_scan(report, "ISM", 3, 0.08)
    add_scan(report, "ISM", 1, date=25)
    add_scan(report, "ISM", 1, condition="Curved")
    report.save()

    saved = load_workbook(path)
    assert saved["Measurements"].max_row == 8
    assert saved["Raw Coordinates"].max_row == 103
    summary = saved["Sample Summary"]
    group_rows = [row for row in list(summary.values)[1:] if row[1:3] == ("ISM", "24_Nov_2026_Flat")]
    assert [row[3] for row in group_rows] == ["T1", "T2", "T3"]
    for row, expected in zip(group_rows, (
        (0.4, 0.36, 0.32, 0.36, 0.04, 3),
        (0.3, 0.28, 0.26, 0.28, 0.02, 3),
        (0.1, 0.08, 0.06, 0.08, 0.02, 3),
    )):
        assert row[4:] == pytest.approx(expected)
    assert len(list(summary.values)) == 12
    assert all("incomplete" not in row[9].number_format for row in summary if
               row[1].value == "ISM" and row[2].value == "24_Nov_2026_Flat")


@pytest.mark.parametrize("repeats", [(1, 2, 4), (1, 2, 3, 4), (0,)])
def test_unexpected_repeats(tmp_path: Path, capsys: pytest.CaptureFixture[str],
                            repeats: tuple[int, ...]) -> None:
    """Keep all scans and suppress every aggregate when any repeat is unexpected."""
    report = Report(tmp_path / "review.xlsx", create=True)
    for repeat in reversed(repeats):
        add_scan(report, "ISM", repeat)
    main.warn_about_repeats(report)
    output = capsys.readouterr().out
    assert "GROUP WARNINGS" in output
    assert "Unexpected measurement number" in output
    assert "Summary requires review." in output
    assert ("Extra repeats" in output) == (len(repeats) > 3)
    report.save()
    saved = load_workbook(report.path)
    assert [row[3] for row in list(saved["Measurements"].values)[1:]] == list(repeats)
    assert saved["Raw Coordinates"].max_row == 1 + len(repeats) * 16
    for row in list(saved["Sample Summary"].rows)[1:]:
        assert [cell.value is not None for cell in row[4:7]] == [
            repeat in repeats for repeat in (1, 2, 3)
        ]
        assert (row[7].value, row[8].value, row[9].value) == (None, None, len(repeats))
        assert "review required" in row[9].number_format


def test_new_workbook_does_not_overwrite(tmp_path: Path) -> None:
    """Protect an existing path both at selection and at atomic publication."""
    path = tmp_path / "master.xlsx"
    report = Report(path, create=True)
    path.write_bytes(b"keep")
    with pytest.raises(FileExistsError):
        report.save()
    with pytest.raises(FileExistsError):
        Report(path, create=True)
    assert path.read_bytes() == b"keep"


def test_legacy_workbook_is_rejected(tmp_path: Path) -> None:
    """Explain why a graph-enabled workbook must be kept separate."""
    path = tmp_path / "legacy.xlsx"
    legacy = Workbook()
    legacy.active.title = "Measurements"
    legacy.active.append(("Original CSV Filename", "Thickness Graph"))
    legacy.active["B2"].hyperlink = "file:///legacy.png"
    legacy.save(path)
    original = path.read_bytes()
    with pytest.raises(ValueError, match="Migration requires separate approval"):
        Report(path, create=False)
    assert path.read_bytes() == original


def run_cli(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, *answers: str | Path) -> int:
    """Drive the terminal prompts and keep generated test files in temporary storage."""
    monkeypatch.setattr(main, "PROJECT", tmp_path)
    monkeypatch.setattr(main, "CONFIG", tmp_path / "config.json")
    responses = iter(answers)
    monkeypatch.setattr("builtins.input", lambda _: input_answer(responses))
    return main.main()


def input_answer(responses: Iterator[str | Path]) -> str:
    """Raise EOF if the CLI asks for any unplanned input."""
    try:
        return str(next(responses))
    except StopIteration as error:
        raise EOFError from error


def test_terminal_modes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                        capsys: pytest.CaptureFixture[str]) -> None:
    """Exercise path retries, all workbook choices, and the shared scan pipeline."""
    sample = tmp_path / "sample"
    sample.mkdir()
    coordinates = "X1(mm);Y1(mm)\n" + "0.25;0.10\n" * 5 + "0.5;0.4\n" * 6
    for repeat in (1, 2, 3):
        good = sample / f"24_Nov_2026_Ref_Flat_S1_Measurement_{repeat}.CSV"
        good.write_text(coordinates)
    (sample / "bad.csv").write_text("invalid")
    path = tmp_path / "master.xlsx"
    assert run_cli(monkeypatch, tmp_path, "?", "1", sample, good, "2", "1", path) == 0
    output = capsys.readouterr().out
    assert "Invalid input path" in output
    assert "Invalid workbook selection" in output
    assert "GROUP WARNINGS" in output
    assert "Missing measurements: 1, 2" in output
    assert "[1/1] SUCCESS | S1 REF - Measurement 3" in output
    assert "CSV files detected: 1" in output
    assert "Analysis units: mm" in output
    assert "Updating sample summaries...\nSaving master workbook..." in output
    assert "Status: Successfully saved." in output
    assert "FAILED IMPORTS" not in output
    assert_import_counts(output, 1, 0, 0, 1)
    assert load_workbook(path)["Measurements"].max_row == 2

    assert run_cli(monkeypatch, tmp_path, "2", tmp_path / "missing", sample, "2") == 0
    output = capsys.readouterr().out
    assert "Invalid input path" in output
    assert "[1/4] SUCCESS | S1 REF - Measurement 1" in output
    assert "[2/4] SUCCESS | S1 REF - Measurement 2" in output
    assert "[3/4] SKIPPED | S1 REF - Measurement 3" in output
    assert "Measurement already exists in workbook." in output
    assert "[4/4] FAILED | bad.csv" in output
    assert "CSV files detected: 4" in output
    assert "FAILED IMPORTS" in output
    assert "[ERROR] bad.csv" in output
    assert "ANALYSIS COMPLETE WITH ERRORS" in output
    assert "Status: Successfully saved." in output
    assert_import_counts(output, 2, 1, 1, 4)
    assert "GROUP WARNINGS" not in output
    before_duplicate = path.read_bytes()
    assert run_cli(monkeypatch, tmp_path, "1", good, "1", path, "3",
                   tmp_path / "missing.xlsx", "3", path) == 0
    output = capsys.readouterr().out
    assert output.count("Invalid workbook selection") == 2
    assert_import_counts(output, 0, 1, 0, 1)
    assert "Status: No new measurements were added. Existing workbook is unchanged." in output
    assert "Saving master workbook..." not in output
    assert path.read_bytes() == before_duplicate
    assert f"File: {path.name}" in output
    assert f"Location: {path}" in output
    assert "\x1b" not in output

    saved = load_workbook(path)
    assert saved["Measurements"].max_row == 4
    assert saved["Raw Coordinates"].max_row == 34
    assert not (tmp_path / "results").exists()
    assert not list(tmp_path.rglob("*.png"))
    assert list(tmp_path.glob("*.xlsx")) == [path]
    assert good.read_text() == coordinates


@pytest.mark.parametrize("create", [True, False])
def test_all_failed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                    capsys: pytest.CaptureFixture[str], create: bool) -> None:
    """Report an unsuccessful import and preserve the workbook and configuration."""
    bad = tmp_path / "bad.csv"
    bad.write_text("invalid")
    path = tmp_path / "master.xlsx"
    if not create:
        report = Report(path, create=True)
        add_scan(report, "REF", 1)
        report.save()
    original = path.read_bytes() if path.exists() else None
    config = tmp_path / "config.json"
    config.write_text('{"last_workbook": "preserve.xlsx"}')
    assert run_cli(monkeypatch, tmp_path, "1", bad, "1" if create else "3", path) == 1
    output = capsys.readouterr().out
    assert "ANALYSIS FAILED" in output
    assert "ANALYSIS COMPLETE" not in output
    assert "FAILED IMPORTS" in output
    assert "Status: No scans were imported. Workbook was not written." in output
    assert "Saving master workbook..." not in output
    assert_import_counts(output, 0, 0, 1, 1)
    assert str(path) in output
    assert (path.read_bytes() if path.exists() else None) == original
    assert config.read_text() == '{"last_workbook": "preserve.xlsx"}'


def assert_import_counts(output: str, imported: int, duplicates: int, failed: int, total: int) -> None:
    """Check each aligned statistic independently."""
    for label, value in (
        ("Successfully imported", imported), ("Duplicates skipped", duplicates),
        ("Failed scans", failed), ("Total files processed", total),
    ):
        assert f"{label:22} : {value}" in output


def test_micrometre_workbook_is_rejected(tmp_path: Path) -> None:
    """Reject a prior µm workbook before reading rows for an append."""
    path = tmp_path / "micrometres.xlsx"
    report = Report(path, create=True)
    add_scan(report, "REF", 1)
    report.save()
    old = load_workbook(path)
    for name in ("Measurements", "Sample Summary"):
        for cell in old[name][1]:
            if cell.value.endswith("(mm)"):
                cell.value = cell.value.replace("(mm)", "(µm)")
    old["Measurements"]["K2"] = 400
    old.save(path)
    before = path.read_bytes()
    with pytest.raises(ValueError, match=r"uses micrometres.*reimport the original CSV"):
        Report(path, create=False)
    assert path.read_bytes() == before


def test_result_precision(tmp_path: Path) -> None:
    """Store a numeric result with precision beyond its six display decimals."""
    report = Report(tmp_path / "precision.xlsx", create=True)
    add_scan(report, "REF", 2, 0.123456789012345)
    original = next(iter(report.rows.values()))[10]
    report.save()
    workbook = load_workbook(report.path)
    for sheet_name, address in (("Measurements", "K2"), ("Sample Summary", "F2"),
                                ("Sample Summary", "H2")):
        cell = workbook[sheet_name][address]
        assert isinstance(cell.value, float)
        assert cell.value == pytest.approx(original, rel=1e-15)
        assert cell.value != round(cell.value, 6)
        assert cell.number_format == "0.000000"
    assert workbook["Raw Coordinates"]["F2"].number_format == "General"


def test_explicit_workbook_extension(tmp_path: Path) -> None:
    """Require a named workbook path to include its extension explicitly."""
    with pytest.raises(ValueError, match=r"Include the \.xlsx extension"):
        Report(tmp_path / "master", create=True)
    assert not list(tmp_path.iterdir())


def test_save_failure_status(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                             capsys: pytest.CaptureFixture[str]) -> None:
    """Report a failed workbook write without crediting a persisted import."""
    scan = tmp_path / "Ref_S1_Measurement_1.csv"
    scan.write_text("X1(mm);Y1(mm)\n" + "0;0.1\n" * 5 + "0;0.4\n" * 6)
    path = tmp_path / "master.xlsx"

    def fail_write(self: Workbook, filename: Path) -> None:
        """Simulate a write error after workbook preparation."""
        raise OSError("Write denied")

    monkeypatch.setattr(Workbook, "save", fail_write)
    assert run_cli(monkeypatch, tmp_path, "1", scan, "1", path) == 1
    output = capsys.readouterr().out
    assert "[1/1] SUCCESS" in output
    assert "Saving master workbook..." in output
    assert "Could not save the workbook: Write denied" in output
    assert "ANALYSIS FAILED" in output
    assert_import_counts(output, 0, 0, 0, 1)
    assert "Status: Save failed. 1 new scan(s) were not saved." in output
    assert "Successfully saved." not in output
    assert not path.exists()
    assert not (tmp_path / "config.json").exists()


def test_ansi_terminal_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    """Reset ANSI styling on supported terminals and disable it elsewhere."""
    monkeypatch.setattr(main.sys.stdout, "isatty", lambda: True)
    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.setenv("WT_SESSION", "test-terminal")
    monkeypatch.delenv("NO_COLOR", raising=False)
    assert main.styled("SUCCESS", main.GREEN) == "\x1b[32mSUCCESS\x1b[0m"
    monkeypatch.setenv("TERM", "dumb")
    assert main.styled("SUCCESS", main.GREEN) == "SUCCESS"
    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.setenv("NO_COLOR", "")
    assert main.styled("SUCCESS", main.GREEN) == "SUCCESS"
    monkeypatch.delenv("NO_COLOR")
    monkeypatch.setattr(main.sys.stdout, "isatty", lambda: False)
    assert main.styled("SUCCESS", main.GREEN) == "SUCCESS"
