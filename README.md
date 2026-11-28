# Electrode thickness analysis

Analyze laboratory CSV scans and consolidate individual measurements, repeat
statistics, and original coordinates in a single Excel workbook.

## Setup and launch

From the project directory, use the existing virtual environment or create one
with a compatible Python installation. The pinned dependencies were tested
with Python 3.14.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

1. Choose **Analyze a single CSV file** and enter the file path, or choose
   **Analyze a sample folder** and enter the folder path. Folder mode reads
   CSV files directly inside the folder. Both options use the same importer.
2. Choose **Create a new workbook**, **Continue the previous workbook**, or
   **Select an existing workbook**. The default new path is
   `workbooks/measurements.xlsx`. Use a fresh path when creating a workbook
   and include the `.xlsx` extension when entering a path.
   The last workbook path is remembered locally in `config.json`.
3. Watch the numbered per-file progress for **SUCCESS**, **SKIPPED**, or
   **FAILED**. The final summary reports counts and whether the workbook was
   saved or left unchanged. Group warnings and failed-file details appear
   when relevant. Invalid path selections can be retried. If every selected
   scan fails, the application exits with an error and leaves the workbook
   and configuration untouched. A mixed run identifies import errors and
   still saves any valid new measurements. Colour is enabled on supported
   interactive terminals, with plain text on redirected output and when
   `NO_COLOR` is set.

The workbook is the only research output. Version 1 generates no graphs or
separate results directory. Older workbooks that report in micrometres (µm)
or contain graph links are rejected and left untouched. Reimport the original
CSVs into a new millimetre workbook at a fresh path.

## Workbook layouts

All three sheets have frozen, bold headers and Excel filters. Measurement and
summary values are stored as millimetre numbers and shown to six decimal
places. Display formatting leaves the numeric values at the precision
supported by Excel and its workbook writer. Raw coordinates retain their
parsed millimetre values and their general number format.

- **Measurements (13 columns)** lists Original CSV Filename, Sample ID,
  Electrode Type, Measurement Number, AVG1 (mm), STD1 (mm), AVG2 (mm),
  STD2 (mm), AVG3 (mm), STD3 (mm), Thickness 1 (mm), Thickness 2 (mm),
  and Thickness 3 (mm). Rows are sorted by sample ID, REF → PURE → ISM,
  filename group, and repeat number. REF and PURE have blank AVG3, STD3,
  Thickness 2, and Thickness 3 cells.
- **Sample Summary (10 columns)** lists Sample ID, Electrode Type,
  Filename Group, Thickness Type, Measurement 1 (mm), Measurement 2 (mm),
  Measurement 3 (mm), Mean Thickness (mm), Sample STD (mm), and Scan Count.
  REF and PURE have a T1 row. ISM has separate T1, T2, and T3 rows.
- **Raw Coordinates (7 columns)** lists Original CSV Filename, Sample ID,
  Electrode Type, Measurement Number, Point Number, X (mm), and Z (mm).
  It records one row per original point in scan order, with one-based point
  numbers. REF and PURE contribute 11 points each, and ISM contributes 16.
  The instrument export labels the Z coordinate as `Y1(mm)`.

## Filename grouping and repeat statistics

Use underscore-separated names such as
`24_Nov_2026_Ref_Flat_V2_S22_Measurement_2.csv`. The reader extracts the
sample, electrode type, and repeat number. The remaining filename tokens
form the experiment group, including the date and conditions. Include those
tokens in every filename and use consistent capitalization, spelling, and
token order. Folder names and lab notes do not contribute to group identity.
The workbook preserves the original basename, including the extension.

A scan with the same sample, electrode, filename group, and repeat number is
skipped, including on later imports. The workbook is saved atomically and the
summary is rebuilt from all stored scans when new scans are added. Use one
running importer per workbook.

A complete group contains exactly repeats 1, 2, and 3. A single scan can be
imported and its thickness appears under its actual repeat number. Missing
slots stay blank. The Sample Summary and terminal identify incomplete groups.
If any unexpected repeat number is present, the workbook shows **review
required** and leaves both aggregate fields blank. Every scan stays in
Measurements and Raw Coordinates, and Scan Count includes every scan.
Summary slots show only repeats 1, 2, and 3.

## Scientific methodology and architecture

The scientific pipeline works in millimetres. The existing electrode classes
group five electrode-top points, six plastic reference points, and five
electrode-bottom points for ISM. Surface averages and standard deviations are
calculated from Z values. T1 is the absolute top-to-plastic mean difference,
T2 is bottom-to-plastic, and T3 is top-to-bottom. Calculated values and raw
coordinates are written in millimetres.

Surface and repeat statistics use sample standard deviation (`ddof=1`) as a
provisional methodology assumption pending lab confirmation. A single valid
repeat has a mean and a blank sample standard deviation. Repeat statistics
operate separately on the per-scan thicknesses for each thickness type.

`models.py` defines the shared measurement data. `readers.py` defines the
reader interface and `csv_reader.py` reads the semicolon-delimited export.
`electrodes.py` groups points and `analysis.py` computes the scientific
results. `main.py` coordinates the workflow, using `file_manager.py` for
discovery and scan identity and `reporting.py` for workbook output.
`visualization.py` is retained for future use and is inactive in Version 1.
Future readers could support OCT and automated point detection through the
existing reader interface.

## Testing and manual verification

Run `python -m pytest` from the project directory. The tests exercise core
math, CSV parsing, synthetic ISM calculations, Excel schema and values,
repeat and duplicate handling, and both terminal modes. Synthetic ISM test
results do not establish validation against experimental ISM data.

For the original REF validation, run `python analysis.py` with the local
reference CSV at the path defined in that module. Expected T1 is
`0.15307995762556903 mm`. To check the Excel output manually, import that CSV
in single-file mode into a fresh workbook and confirm T1 displays as
`0.153080 mm`, Sample Summary puts it under Measurement 2, and Raw Coordinates
contains 11 points. Reimport into the same workbook to check duplicate
handling, then append an available matching repeat to check summary updates.
