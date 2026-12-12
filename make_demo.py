"""Create two clearly labeled, fully synthetic instrument exports.

Neither dataset is fitted to or sampled from the original lab measurements.
"""
import csv
from pathlib import Path

import numpy as np

from analyze import REQUIRED


def write_demo(path: Path, separation: bool):
    rng = np.random.default_rng(42)
    n = 120
    temperature = np.linspace(120, 330, n)
    intended = np.arange(n) % 3 - 1
    current = 0.0003 + rng.normal(0, 4e-6, n)
    drift_bd = 38 + 0.12 * (temperature - 120)
    drift_ac = -32 - 0.09 * (temperature - 120)
    amplitude = 6.0 if separation else 0.0
    rbd = drift_bd + amplitude * intended + rng.normal(0, .025, n)
    rac = drift_ac - amplitude * intended + rng.normal(0, .025, n)
    voltage_offset = 0.0001 * np.sin(temperature / 30)
    fields = {
        "Temperature (K)": temperature,
        "B-Field (Gauss)": np.full(n, 30.0),
        "sample I AC": current, "sample I -AC": -current,
        "sample I BD": current, "sample I -BD": -current,
        "Voltage BD": current * rbd + voltage_offset,
        "Voltage -BD": -current * rbd + voltage_offset,
        "Voltage AC": current * rac + voltage_offset,
        "Voltage -AC": -current * rac + voltage_offset,
    }
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream, delimiter="\t")
        writer.writerow(["SYNTHETIC DEMO — not experimental data"])
        writer.writerow([f"Known injected field-correlated component: {amplitude:g} ohm"])
        writer.writerow([])
        writer.writerow(REQUIRED)
        writer.writerows(zip(*(fields[k] for k in REQUIRED)))


if __name__ == "__main__":
    write_demo(Path("synthetic_overlap.tsv"), separation=False)
    write_demo(Path("synthetic_separation.tsv"), separation=True)
    print("Wrote synthetic_overlap.tsv and synthetic_separation.tsv")
