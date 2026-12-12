"""Test fixed Gaia ephemerides using paired NEOWISE visit photometry."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

import numpy as np

HERE = Path(__file__).resolve().parent
EPOCH_MJD = 51544.5 + 17.5 * 365.25


def visits(source, cache):
    sid = source["source_id"]
    path = cache / f"{sid}.tbl"
    if path.exists():
        raw = path.read_bytes()
    else:
        with urlopen(source["url"], timeout=60) as response:
            raw = response.read()
    lines = raw.decode().splitlines()
    columns = next(line for line in lines if line.startswith("|")).strip("|").split("|")
    rows = sorted(" ".join(r.split()) for r in lines if r.strip() and not r.startswith(("\\", "|")))
    # IRSA embeds the request timestamp in the file header.
    if hashlib.sha256("\n".join(rows).encode()).hexdigest() != source["measurement_sha256"]:
        raise ValueError(f"Changed measurements for {sid}")
    if not path.exists():
        path.write_bytes(raw)
    selected = []
    for row in rows:
        r = dict(zip(map(str.strip, columns), row.split(), strict=True))
        if (
            r["cc_flags"] == "0000"
            and r["ph_qual"] == "AA"
            and r["moon_masked"] == "00"
            and r["nb"] == "1"
            and r["na"] == "0"
            and float(r["dist"]) < 1.8
            and all(float(r[k]) > 0 for k in ("qual_frame", "qi_fact", "saa_sep"))
        ):
            selected.append([float(r[k]) for k in ("mjd", "w1mpro", "w2mpro", "dist")])
    a = np.array(sorted(selected))
    for block in np.split(a, np.flatnonzero(np.diff(a[:, 0]) > 10) + 1):
        if len(block) >= 4:
            t, w1, w2, dist = np.median(block, axis=0)
            yield {
                "source_id": sid,
                "raw_count": len(rows),
                "n": len(block),
                "mjd": round(t, 8),
                "w1": round(w1, 5),
                "w2": round(w2, 5),
                "separation_arcsec": round(dist, 6),
            }


def test_period(source, records, harmonic):
    t, w1, w2 = np.array([[float(r[k]) for r in records] for k in ("mjd", "w1", "w2")])
    dt = t - EPOCH_MJD - source["tp"]
    p = source["period"]
    phase = 2 * np.pi * harmonic * dt / p
    year = (t - t.mean()) / 365.25
    season = year * 2 * np.pi
    nuisance = np.column_stack((np.ones(len(t)), year, np.cos(season), np.sin(season)))
    projection = np.eye(len(t)) - nuisance @ np.linalg.pinv(nuisance)
    wave = np.column_stack((np.cos(phase), np.sin(phase)))
    response = projection @ wave
    brightness = (w1 + w2) / 2
    residual = projection @ brightness
    # One common sign per visit preserves simultaneous W1 and W2 fluctuations.
    signs = np.random.default_rng(741).choice([-1, 1], size=(len(t), 20000))
    fit = np.linalg.pinv(response)
    null = np.linalg.norm(fit @ (residual[:, None] * signs), axis=0)
    threshold = np.quantile(null, 0.99)
    amplitude = np.linalg.norm(fit @ residual)
    angles = np.arange(72) * 2 * np.pi / 72
    recovered = []
    for offset in np.linspace(-1, 1, 21):
        trial = p + offset * source["period_error"]
        trial_phase = 2 * np.pi * harmonic * dt / trial
        injected = 0.025 * np.sin(trial_phase[:, None] + angles)
        amplitudes = np.linalg.norm(fit @ (residual[:, None] + projection @ injected), axis=0)
        recovered.append(int(np.count_nonzero(amplitudes > threshold)))
    ecc = source["eccentricity"]
    anomaly = np.arccos(ecc)
    half_window = p * (anomaly - ecc * np.sin(anomaly)) / (2 * np.pi)
    nearest = np.min(abs((dt + p / 2) % p - p / 2))
    return {
        "source_id": source["source_id"],
        "harmonic": harmonic,
        "visits": len(t),
        "exposures": sum(int(r["n"]) for r in records),
        "w1_range_mag": round(np.ptp(w1), 5),
        "w2_range_mag": round(np.ptp(w2), 5),
        "amplitude_mag": round(amplitude, 6),
        "null99_mag": round(threshold, 6),
        "nominal_recoveries": recovered[10],
        "min_recoveries": min(recovered),
        "closest_visit_days": round(nearest, 4),
        "periastron_half_window_days": round(half_window, 4),
    }


def save(name, rows):
    with (HERE / name).open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", type=Path, help="Read or download raw tables and rebuild visit medians")
    args = parser.parse_args()
    sources = json.loads((HERE / "inputs.json").read_text())
    if args.cache:
        args.cache.mkdir(parents=True, exist_ok=True)
        save("visits.csv", [v for s in sources for v in visits(s, args.cache)])
    with (HERE / "visits.csv").open() as stream:
        records = list(csv.DictReader(stream))
    results = []
    for source in sources:
        sample = [r for r in records if r["source_id"] == source["source_id"]]
        for harmonic in (1, 2):
            results.append(test_period(source, sample, harmonic))
    save("tests.csv", results)
    print(f"{len(records)} visits, {len(results)} fixed-period tests")


if __name__ == "__main__":
    main()
