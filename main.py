"""Present the terminal interface and coordinate the CSV-to-Excel pipeline."""

import json
import os
import sys
from pathlib import Path

from analysis import analyze_measurement
from csv_reader import CSVReader
from file_manager import discover_csv_files, scan_key
from reporting import EXPECTED_REPEATS, Report

PROJECT = Path(__file__).resolve().parent
CONFIG = PROJECT / "config.json"
WIDTH = 48
RULE = "-" * WIDTH
BORDER = "=" * WIDTH
GREEN, YELLOW, RED, BOLD = "32", "33", "31", "1"


def styled(message: str, code: str) -> str:
    """Apply ANSI formatting only when the output terminal supports it."""
    term = os.environ.get("TERM", "")
    if not sys.stdout.isatty() or "NO_COLOR" in os.environ or term.lower() == "dumb":
        return message
    # Older Windows consoles may treat ANSI escape codes as literal text.
    if os.name == "nt" and not (
        os.environ.get("WT_SESSION") or os.environ.get("ANSICON")
        or os.environ.get("ConEmuANSI") == "ON"
    ):
        return message
    if not term and os.name != "nt":
        return message
    return f"\033[{code}m{message}\033[0m"


def section(title: str, *, banner: bool = False, code: str = BOLD) -> None:
    """Print a heading with a consistent separator and spacing."""
    print()
    if banner:
        print(styled(f" {title} ".center(WIDTH, "="), code))
    else:
        print(styled(title, code))
        print(RULE)


def choose_workbook() -> tuple[Path, bool]:
    """Prompt for a new, previous, or existing workbook path."""
    section("WORKBOOK OPTIONS")
    print("[1] Create a new workbook\n[2] Continue the previous workbook\n[3] Select an existing workbook")
    choice = input("\nSelect option: ").strip()
    if choice == "1":
        default = PROJECT / "workbooks" / "measurements.xlsx"
        value = input(f"New workbook path [{default}]: ").strip()
        return (Path(value).expanduser() if value else default), True
    if choice == "2":
        try:
            return Path(json.loads(CONFIG.read_text())["last_workbook"]), False
        except (OSError, ValueError, TypeError, KeyError) as error:
            raise ValueError("No previous workbook is configured. Choose option 1 or 3.") from error
    if choice == "3":
        value = input("Existing workbook path: ").strip()
        if value:
            return Path(value).expanduser(), False
    raise ValueError("Enter a workbook option and path where required.")


def choose_csv_files() -> list[Path]:
    """Prompt for an analysis mode and retry paths until they match that mode."""
    section("ANALYSIS MODE")
    print("[1] Analyze a single CSV file\n[2] Analyze an entire sample folder")
    while True:
        mode = input("\nSelect option: ").strip()
        if mode in ("1", "2"):
            break
        print(styled("Enter 1 for a single file or 2 for a sample folder.", RED))

    prompt = "CSV file path: " if mode == "1" else "Sample folder path: "
    while True:
        value = input(prompt).strip()
        try:
            if not value:
                raise ValueError("Enter a path.")
            path = Path(value).expanduser()
            if mode == "1":
                if not path.is_file() or path.suffix.lower() != ".csv":
                    raise ValueError("Enter the path to an existing CSV file.")
                return [path]
            files = discover_csv_files(path)
            if files:
                return files
            print(styled(f"No CSV files found in {path}.", RED))
        except (OSError, RuntimeError, ValueError) as error:
            print(styled(f"Invalid input path: {error}", RED))


def open_report() -> Report:
    """Retry workbook selection when the requested workbook cannot be opened."""
    while True:
        try:
            path, create = choose_workbook()
            return Report(path, create=create)
        except (EOFError, KeyboardInterrupt):
            raise
        except Exception as error:
            print(styled(f"Invalid workbook selection: {error}", RED))


def scan_progress(index: int, total: int, status: str, label: str, reason: str = "") -> None:
    """Print one numbered outcome for a scan and its reason when applicable."""
    code = {"SUCCESS": GREEN, "SKIPPED": YELLOW, "FAILED": RED}[status]
    counter = f"[{index}/{total}]"
    print(f"{counter} {styled(status, code)} | {label}")
    if reason:
        print(f"{' ' * (len(counter) + 1)}{reason}")


def process_files(files: list[Path], report: Report) -> tuple[int, int, list[tuple[str, str]]]:
    """Process scans independently and return added, duplicate, and error details."""
    reader = CSVReader()
    added = duplicates = 0
    errors: list[tuple[str, str]] = []
    for index, path in enumerate(files, start=1):
        label = path.name
        try:
            scan = reader.read(str(path))
            label = f"{scan.sample_id} {scan.electrode_type} - Measurement {scan.measurement_number}"
            key = scan_key(scan.filename, scan.sample_id, scan.electrode_type, scan.measurement_number)
            if report.has_scan(key):
                duplicates += 1
                scan_progress(index, len(files), "SKIPPED", label,
                              "Measurement already exists in workbook.")
                continue
            report.add_scan(analyze_measurement(scan))
        except Exception as error:
            reason = str(error) or type(error).__name__
            errors.append((path.name, reason))
            scan_progress(index, len(files), "FAILED", label, reason)
        else:
            added += 1
            scan_progress(index, len(files), "SUCCESS", label)
    return added, duplicates, errors


def warn_about_repeats(report: Report) -> None:
    """Show missing and unexpected repeats in a dedicated section when present."""
    has_warnings = False
    for (sample, electrode, experiment), scans in report.repeat_groups().items():
        missing = set(EXPECTED_REPEATS) - scans.keys()
        unexpected = scans.keys() - EXPECTED_REPEATS
        if not (missing or unexpected):
            continue
        if not has_warnings:
            section("GROUP WARNINGS", banner=True)
            has_warnings = True
        print()
        print(f"{styled('[WARNING]', YELLOW)} {sample} {electrode}")
        print(f"          Experiment: {experiment or 'no additional filename tokens'}")
        if missing:
            plural = "" if len(missing) == 1 else "s"
            numbers = ", ".join(str(number) for number in sorted(missing))
            print(f"          Missing measurement{plural}: {numbers}")
        if unexpected:
            plural = "" if len(unexpected) == 1 else "s"
            numbers = ", ".join(str(number) for number in sorted(unexpected))
            print(f"          Unexpected measurement number{plural}: {numbers}")
            if len(scans) > len(EXPECTED_REPEATS):
                print(f"          Extra repeats: {len(scans)} scans; expected 3.")
            print("          Summary requires review.")


def show_failed_imports(errors: list[tuple[str, str]]) -> None:
    """List failed source files and their original validation messages."""
    if errors:
        section("FAILED IMPORTS", banner=True)
        for filename, reason in errors:
            print(f"\n{styled('[ERROR]', RED)} {filename}\n        {reason}")


def show_summary(path: Path, *, imported: int, duplicates: int, failed: int, total: int,
                 status: str, outcome: str, code: str) -> None:
    """Show final scan counts and the disposition of the selected workbook."""
    section(outcome, banner=True, code=f"1;{code}")
    section("IMPORT SUMMARY")
    for label, count in (
        ("Successfully imported", imported), ("Duplicates skipped", duplicates),
        ("Failed scans", failed), ("Total files processed", total),
    ):
        print(f"{label:22} : {count}")
    section("WORKBOOK")
    print(f"File: {path.name}\nLocation: {path}\n\nStatus: {styled(status, code)}\n")
    print(BORDER)


def main() -> int:
    """Run the import, report its outcome, and remember a successful workbook."""
    try:
        print(BORDER)
        print(styled("ELECTRODE THICKNESS ANALYSIS | V1.0".center(WIDTH), BOLD))
        print(BORDER)
        files = choose_csv_files()
        report = open_report()
        section("BEGIN ANALYSIS", banner=True)
        print(f"\nCSV files detected: {len(files)}\nAnalysis units: mm\n")
        added, duplicates, errors = process_files(files, report)
        failed = len(errors)
        warn_about_repeats(report)
        show_failed_imports(errors)

        save_error = None
        if added:
            print(f"\n{RULE}\nUpdating sample summaries...")
            try:
                report.save(before_write=lambda: print("Saving master workbook..."))
            except Exception as error:
                save_error = error
                print(styled(f"[ERROR] Could not save the workbook: {error}", RED))

        if save_error is not None or failed == len(files):
            status = (f"Save failed. {added} new scan(s) were not saved." if save_error is not None
                      else "No scans were imported. Workbook was not written.")
            show_summary(report.path, imported=0, duplicates=duplicates, failed=failed,
                         total=len(files), status=status, outcome="ANALYSIS FAILED", code=RED)
            return 1

        try:
            CONFIG.write_text(json.dumps({"last_workbook": str(report.path)}, indent=2) + "\n")
        except OSError as error:
            print(styled(f"Warning: could not remember the workbook path: {error}", YELLOW))
        status = ("Successfully saved." if added else
                  "No new measurements were added. Existing workbook is unchanged.")
        outcome = "ANALYSIS COMPLETE WITH ERRORS" if failed else "ANALYSIS COMPLETE"
        code = YELLOW if failed or not added else GREEN
        show_summary(report.path, imported=added, duplicates=duplicates, failed=failed,
                     total=len(files), status=status, outcome=outcome, code=code)
        return 0
    except (EOFError, KeyboardInterrupt):
        print(styled("\nImport cancelled.", RED))
        return 1
    except Exception as error:
        print(styled(f"Import failed: {error}", RED))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
