"""Render a PNG for one analyzed scan using the existing electrode grouping."""

from hashlib import sha256
from pathlib import Path

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from electrodes import ISMElectrode, SingleSurfaceElectrode
from models import MeasurementResult


def save_graph(result: MeasurementResult, folder: Path) -> Path:
    """Plot raw coordinates in mm and annotate surface statistics and thickness in µm."""
    measurement = result.measurement
    electrode = ISMElectrode() if measurement.electrode_type == "ISM" else SingleSurfaceElectrode()
    groups = electrode.group_measurements(measurement)
    surfaces = [
        ("Electrode top", result.avg1, result.std1, "#16718d"),
        ("Plastic reference", result.avg2, result.std2, "#bb542e"),
        ("Electrode bottom", result.avg3, result.std3, "#42754b"),
    ]

    figure = Figure(figsize=(9, 5), layout="constrained")
    canvas = FigureCanvasAgg(figure)
    axes = figure.subplots()
    for points, (label, average, std, color) in zip(groups, surfaces):
        x = [point.x for point in points]
        axes.scatter(x, [point.z for point in points], color=color, label=label)
        axes.axhline(average, color=color, linestyle="--", linewidth=1,
                     label=f"{label} mean {average * 1000:.2f} µm · SD {std * 1000:.2f} µm")

    thicknesses = (result.thickness1, result.thickness2, result.thickness3)
    annotation = "   |   ".join(
        f"T{number} = {value * 1000:.2f} µm"
        for number, value in enumerate(thicknesses, start=1) if value is not None
    )
    figure.suptitle(measurement.filename, fontsize=10, wrap=True)
    axes.set(title=annotation, xlabel="X (mm)", ylabel="Z (mm)")
    axes.grid(alpha=0.2)
    axes.legend(loc="upper left", bbox_to_anchor=(1.01, 1), fontsize=8)

    folder.mkdir(parents=True, exist_ok=True)
    # Bound the output filename length while keeping it unique to the source name.
    digest = sha256(measurement.filename.encode()).hexdigest()[:16]
    path = folder / f"{measurement.sample_id[:24]}_{measurement.electrode_type}_{digest}.png"
    canvas.print_png(path)
    return path
