"""Measure independent NEOWISE eclipse depths using fixed Gaia DR4 timing."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

import numpy as np
from astropy.coordinates import EarthLocation, SkyCoord
from astropy.time import Time
from astropy.utils import iers

HERE = Path(__file__).resolve().parent
G = json.loads((HERE / "ephemeris.json").read_text())
# The second Gaussian is the deeper eclipse in Gaia G.
CENTERS = np.array([G[f"geom_model_gaussian{i}_phase"] for i in (2, 1)])
SIGMAS = np.array([G[f"geom_model_gaussian{i}_sigma"] for i in (2, 1)])


def rebuild(cache):
    path = cache / (G["source_id"] + ".tbl")
    if path.exists():
        raw = path.read_bytes()
    else:
        with (HERE / "sources.csv").open() as stream:
            url = next(r["url"] for r in csv.DictReader(stream) if r["name"] == path.name)
        with urlopen(url, timeout=60) as response:
            raw = response.read()
    lines = raw.decode().splitlines()
    fields = next(line for line in lines if line.startswith("|")).strip("|").split("|")
    rows = sorted(" ".join(line.split()) for line in lines if line.strip() and not line.startswith(("\\", "|")))
    if hashlib.sha256("\n".join(rows).encode()).hexdigest() != G["measurement_sha256"]:
        raise ValueError("Unexpected NEOWISE data")
    if not path.exists():
        cache.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    selected = []
    for line in rows:
        r = dict(zip(map(str.strip, fields), line.split(), strict=True))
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
    np.savetxt(
        HERE / "measurements.csv",
        sorted(selected),
        delimiter=",",
        fmt=["%.8f", "%.3f", "%.3f", "%.6f"],
        header="mjd_utc,w1,w2,separation_arcsec",
        comments="",
    )


def run():
    mjd, w1, w2, sep = np.loadtxt(HERE / "measurements.csv", delimiter=",", skiprows=1).T
    iers.conf.auto_download = False
    t = Time(mjd, format="mjd", scale="utc", location=EarthLocation.from_geocentric(0, 0, 0, unit="m"))
    delay = t.light_travel_time(SkyCoord(G["ra"], G["dec"], unit="deg"))
    phase = (t.tcb.jd + delay.to_value("day") - 2455197.5 - G["reference_time"]) * G["frequency"] % 1
    visit = np.cumsum(np.r_[0, np.diff(mjd) > 10])
    groups = np.unique(visit)
    mag = np.column_stack((w1, w2))
    # Remove per-visit offsets from both the photometry and the templates.
    basis = np.eye(len(groups))[visit]
    average = np.linalg.pinv(basis)
    y = mag - basis @ (average @ mag)

    def fit(p, mask=None, width=1.0):
        z = ((p[:, None] - CENTERS + 0.5) % 1 - 0.5) / SIGMAS
        x = np.exp(-0.5 * (z / width) ** 2)
        x -= basis @ (average @ x)
        obs = y
        if mask is not None:
            x, obs = x[mask], y[mask]
        b = np.linalg.lstsq(x, obs, rcond=None)[0]
        return b, float(np.sum(obs**2) - np.sum((obs - x @ b) ** 2))

    b, gain = fit(phase)
    rng = np.random.default_rng(488351)
    null = [fit((phase + rng.random(len(groups))[visit]) % 1)[1] for _ in range(1999)]
    loco = np.array([fit(phase, visit != v)[0] for v in groups])
    z = abs((phase[:, None] - CENTERS + 0.5) % 1 - 0.5) / SIGMAS
    baseline = np.min(z, axis=1) > 3
    core = []
    for event in range(2):
        offsets = []
        for v in groups:
            inside = (visit == v) & (z[:, event] < 1)
            outside = (visit == v) & baseline
            if inside.any() and outside.sum() >= 3:
                offsets.append(np.median(mag[inside], axis=0) - np.median(mag[outside], axis=0))
        core.append({"visits": len(offsets), "median_dip": np.median(offsets, axis=0).round(5).tolist()})
    out = {
        "source_id": G["source_id"],
        "pairs": len(mjd),
        "visits": len(groups),
        "median_offset_arcsec": float(np.median(sep)),
        "depths": b.round(6).tolist(),
        "first_11_visits": fit(phase, visit < 11)[0].round(6).tolist(),
        "last_10_visits": fit(phase, visit >= 11)[0].round(6).tolist(),
        "leave_one_visit_min": loco.min(axis=0).round(6).tolist(),
        "leave_one_visit_max": loco.max(axis=0).round(6).tolist(),
        "width_80_percent": fit(phase, width=0.8)[0].round(6).tolist(),
        "width_120_percent": fit(phase, width=1.2)[0].round(6).tolist(),
        "core_vs_baseline": core,
        "sum_squared_error_reduction": round(gain, 6),
        "phase_rotations": len(null),
        "as_large": int(np.count_nonzero(np.array(null) >= gain)),
    }
    (HERE / "depths.json").write_text(json.dumps(out, indent=2) + "\n")
    print(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", type=Path)
    args = parser.parse_args()
    if args.cache:
        rebuild(args.cache)
    run()
