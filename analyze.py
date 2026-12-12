"""Rebuild the Hall-effect diagnostic from a tab-separated instrument export.

This portable refactor preserves the original analysis order and bootstrap seed.
Intended field labels are a testable assumption, not a measurement of B.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

LABELS = ("Intended −B", "Intended 0", "Intended +B")
COLORS = ("#2563eb", "#687383", "#dc5626")
MARKERS = ("o", "s", "^")
REFERENCE_CURRENT_A = 0.0003001
REQUIRED = (
    "Temperature (K)", "B-Field (Gauss)",
    "sample I AC", "sample I -AC", "sample I BD", "sample I -BD",
    "Voltage BD", "Voltage -BD", "Voltage AC", "Voltage -AC",
)


def read_export(path: Path) -> dict[str, np.ndarray]:
    """Locate the instrument header, then parse complete rows in original order."""
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.reader(stream, delimiter="\t"))
    header_index = next(
        (i for i, row in enumerate(rows) if all(name in row for name in REQUIRED)),
        None,
    )
    if header_index is None:
        raise ValueError("No header with all the required temperature, field, current and voltage columns.")
    header = rows[header_index]
    indices = [header.index(name) for name in REQUIRED]
    complete = []
    for line_number, row in enumerate(rows[header_index + 1:], header_index + 2):
        if not any(cell.strip() for cell in row):
            continue
        try:
            complete.append([float(row[i]) for i in indices])
        except (IndexError, ValueError) as exc:
            raise ValueError(f"Malformed measurement at input line {line_number}; cannot preserve grouping.") from exc
    data = np.array(complete, dtype=float)
    if data.ndim != 2 or len(data) < 9 or not np.isfinite(data).all():
        raise ValueError("Need at least nine finite measurement rows.")
    return dict(zip(REQUIRED, data.T))


def transverse_channels(data):
    """Current-reversal resistance estimate under the stated diagonal wiring assumption."""
    delta_ac = data["sample I AC"] - data["sample I -AC"]
    delta_bd = data["sample I BD"] - data["sample I -BD"]
    if np.any(delta_ac == 0) or np.any(delta_bd == 0):
        raise ValueError("A current-reversal denominator is zero; inspect these records before analysis.")
    rbd = (data["Voltage BD"] - data["Voltage -BD"]) / delta_ac
    rac = (data["Voltage AC"] - data["Voltage -AC"]) / delta_bd
    metrics = {
        "raw_BD_mV": data["Voltage BD"] * 1e3,
        "raw_AC_mV": data["Voltage AC"] * 1e3,
        "normalized_BD_mV": rbd * REFERENCE_CURRENT_A * 1e3,
        "normalized_AC_mV": rac * REFERENCE_CURRENT_A * 1e3,
    }
    # R_perp / B_recorded is a diagnostic proxy, not a validated Hall coefficient.
    # Do not divide at zero field or silently discard such records.
    b_tesla = data["B-Field (Gauss)"] * 1e-4
    if not np.any(b_tesla == 0):
        metrics["apparent_BD_m2_C"] = rbd / b_tesla
        metrics["apparent_AC_m2_C"] = rac / b_tesla
    return metrics


def match_temperatures(temperature, groups, excluded_records):
    """Use zero-group temperatures within the common range; no extrapolation."""
    valid = np.ones(len(temperature), dtype=bool)
    for record in excluded_records:
        if not 1 <= record <= len(temperature):
            raise ValueError(f"Excluded record {record} is outside the data range.")
        valid[record - 1] = False
    selections = [(groups == group) & valid for group in range(3)]
    arrays = [temperature[mask] for mask in selections]
    if any(len(a) < 2 for a in arrays):
        raise ValueError("Each intended group needs at least two temperatures.")
    if any(np.any(np.diff(a) <= 0) for a in arrays):
        raise ValueError("Temperature within a group must be strictly increasing. Inspect the sweep or explicitly flag anomalous records.")
    lower = max(a.min() for a in arrays)
    upper = min(a.max() for a in arrays)
    grid = arrays[1][(arrays[1] >= lower) & (arrays[1] <= upper)]
    if len(grid) < 2:
        raise ValueError("The groups do not share enough temperature coverage.")
    return grid, selections


def block_bootstrap_mean(values, rng, block=5, reps=10000):
    """Circular moving-block bootstrap of the mean; exploratory, not instrument uncertainty."""
    n = len(values)
    starts = rng.integers(0, n, size=(reps, int(np.ceil(n / block))))
    indices = ((starts[:, :, None] + np.arange(block)) % n).reshape(reps, -1)[:, :n]
    return np.quantile(values[indices].mean(axis=1), [0.025, 0.975]).tolist()


def summarize(data, excluded_records=()):
    temperature = data["Temperature (K)"]
    groups = np.arange(len(temperature)) % 3
    metrics = transverse_channels(data)
    grid, selections = match_temperatures(temperature, groups, excluded_records)
    rng = np.random.default_rng(20260908)
    summary = {}
    for name, values in metrics.items():
        stats = []
        for k in range(3):
            z = values[groups == k]
            stats.append({
                "group": LABELS[k], "n": len(z), "mean": float(z.mean()),
                "median": float(np.median(z)), "sd": float(z.std(ddof=1)),
            })
        aligned = np.array([
            np.interp(grid, temperature[mask], values[mask]) for mask in selections
        ])
        contrasts = []
        for k, j in ((2, 0), (0, 1), (2, 1)):
            z = aligned[k] - aligned[j]
            contrasts.append({
                "contrast": f"{LABELS[k]} minus {LABELS[j]}",
                "n": len(z), "mean": float(z.mean()), "median": float(np.median(z)),
                "95pct_block_bootstrap_CI": block_bootstrap_mean(z, rng),
                "rms": float(np.sqrt(np.mean(z * z))),
            })
        summary[name] = {"groups": stats, "temperature_matched_contrasts": contrasts}
    field = data["B-Field (Gauss)"]
    summary["metadata"] = {
        "rows": len(temperature),
        "B_range_G": [float(field.min()), float(field.max())],
        "temperature_range_K": [float(temperature.min()), float(temperature.max())],
        "temperature_matched_n": len(grid),
        "excluded_from_temperature_matching_1based": list(excluded_records),
        "assumptions": "Intended groups by row order, inferred AC/BD wiring, voltage in V, current in A.",
        "proxy_note": "Diagnostic only; omitted entirely if any recorded B is zero.",
    }
    return summary, metrics


def make_plots(metrics, out):
    n = len(metrics["raw_BD_mV"])
    groups = np.arange(n) % 3
    records = np.arange(1, n + 1)
    plt.rcParams.update({
        "font.size": 11, "axes.spines.top": False,
        "axes.spines.right": False, "figure.dpi": 160,
    })

    def panel(ax, y, title, unit):
        for k in range(3):
            m = groups == k
            ax.plot(records[m], y[m], color=COLORS[k], marker=MARKERS[k],
                    ms=3.5, lw=.8, label=LABELS[k], alpha=.85)
        ax.set(title=title, xlabel="Record number (original order)", ylabel=unit)
        ax.grid(alpha=.18)
        ax.axhline(0, color="black", lw=.6)

    fig, ax = plt.subplots(2, 2, figsize=(11, 8), layout="constrained")
    for axes, name, title in zip(ax.flat, list(metrics)[:4], (
        "Raw Voltage BD", "Raw Voltage AC",
        "BD: current-reversal slope × 0.3001 mA",
        "AC: current-reversal slope × 0.3001 mA",
    )):
        panel(axes, metrics[name], title, "Transverse voltage (mV)")
    ax[0, 0].legend()
    fig.suptitle("Candidate Hall-voltage channels: comparison by intended field", fontsize=15)
    fig.savefig(out / "hall_voltage.png")
    plt.close(fig)
    if "apparent_BD_m2_C" in metrics:
        fig, ax = plt.subplots(1, 2, figsize=(11, 4.8), layout="constrained")
        for axes, name, title in zip(ax, ("apparent_BD_m2_C", "apparent_AC_m2_C"), ("BD channel", "AC channel")):
            panel(axes, metrics[name] / 1000, title, "Apparent R_H / thickness (10³ m²/C)")
        ax[0].legend()
        fig.suptitle("Diagnostic only: transverse resistance ÷ recorded B", fontsize=15)
        fig.supxlabel("Not a validated Hall coefficient: actual field and wiring unverified; thickness absent.", fontsize=10)
        fig.savefig(out / "hall_coefficient_proxy.png")
        plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="Tab-separated instrument export.")
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--exclude-record", action="append", type=int, default=[],
                        help="One-based original data record excluded only from temperature matching; repeat as needed.")
    args = parser.parse_args()
    data = read_export(args.input)
    summary, metrics = summarize(data, args.exclude_record)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    make_plots(metrics, args.output_dir)
    (args.output_dir / "stats.json").write_text(json.dumps(summary, indent=2) + "\n")
    for name in ("normalized_BD_mV", "normalized_AC_mV"):
        result = summary[name]["temperature_matched_contrasts"][0]
        lower, upper = result["95pct_block_bootstrap_CI"]
        print(f"{name}: +B minus −B = {1000 * result['mean']:.2f} μV; "
              f"exploratory interval [{1000 * lower:.2f}, {1000 * upper:.2f}] μV")
    print(f"Wrote figures and statistics to {args.output_dir}")


if __name__ == "__main__":
    main()
