"""Search the infrared and optical data separately with no Gaia period, phase or eclipse-shape inputs."""

import hashlib
import json
from pathlib import Path

import numpy as np
from astropy.coordinates import EarthLocation, SkyCoord
from astropy.time import Time
from astropy.utils import iers
from scipy.optimize import least_squares

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1] / "creative-2026-12-12/eclipse-photometry/measurements.csv"
REF = 2458500.5


def load():
    if (
        hashlib.sha256(SOURCE.read_bytes()).hexdigest()
        != "0762189516bb51edeb01f2488c210ada6856f2213fb5f37dee7e80b78c8197af"
    ):
        raise ValueError("Unexpected infrared data")
    m, w1, w2, _ = np.loadtxt(SOURCE, delimiter=",", skiprows=1).T
    iers.conf.auto_download = False
    t = Time(m, format="mjd", scale="utc", location=EarthLocation.from_geocentric(0, 0, 0, unit="m"))
    delay = t.light_travel_time(SkyCoord(60.5900180996999, -32.001083702562575, unit="deg"))
    return t.tcb.jd + delay.to_value("day") - REF, np.column_stack((w1, w2)), np.cumsum(np.r_[0, np.diff(m) > 10])


def center(y, v):
    b = np.eye(v.max() + 1)[v]
    return y - b @ (np.linalg.pinv(b) @ y)


def search(t, y):
    # Bin into 100 phase cells and slide a five-cell box over both eclipse locations.
    grid = np.arange(0.25, 1 / 0.30, 1 / (50 * np.ptp(t)))
    score = np.zeros(len(grid))
    phase = np.zeros(len(grid))
    for i in range(0, len(grid), 1024):
        f = grid[i : i + 1024]
        ix = (np.floor(t[None, :] * f[:, None] * 100).astype(int) % 100 + np.arange(len(f))[:, None] * 100).ravel()
        n = len(f)

        def box(weights, ix=ix, n=n):
            cells = np.bincount(ix, weights, minlength=n * 100).reshape(-1, 100)
            return sum(np.roll(cells, k, axis=1) for k in range(-2, 3))

        count = box(None)
        gain = np.maximum(0, box(np.tile(y.mean(axis=1), len(f)))) ** 2 / np.maximum(count, 1)
        gain[count < 4] = 0
        pair = gain + np.roll(gain, 50, axis=1)
        k = np.argmax(pair[:, :50], axis=1)
        row = np.arange(len(f))
        score[i : i + len(f)] = pair[row, k]
        phase[i : i + len(f)] = (k + 0.5 + 50 * (gain[row, k] < gain[row, k + 50])) / 100
    seeds = []
    for k in np.argsort(score)[::-1]:
        if all(abs(grid[k] - p[0]) > 0.1 / np.ptp(t) for p in seeds):
            seeds.append([grid[k], phase[k], 0.5, 0.02, 0.02])
            if len(seeds) == 32:
                break
    return np.array(seeds)


def fit(t, y, v, seed):
    b = np.eye(v.max() + 1)[v]
    avg = np.linalg.pinv(b)

    def model(p):
        f, a, d, w1, w2 = p
        z = ((t[:, None] * f - a - [0, d] + 0.5) % 1 - 0.5) / [w1, w2]
        x = np.exp(-0.5 * z * z)
        x -= b @ (avg @ x)
        coef = np.linalg.lstsq(x, y, rcond=None)[0]
        return (y - x @ coef).ravel(), coef

    f, a = seed[:2]
    sol = least_squares(
        lambda p: model(p)[0],
        seed,
        bounds=([f - 0.1 / np.ptp(t), a - 0.09, 0.36, 0.006, 0.006], [f + 0.1 / np.ptp(t), a + 0.09, 0.64, 0.07, 0.07]),
        x_scale="jac",
        max_nfev=120,
    )
    r, depth = model(sol.x)
    return sol.x, r @ r, depth, sol.success


def optical():
    raw = (HERE / "asassn.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != "c2fc7727700a937173772c7026cbc7a24383747fee26b942e9b1950cc101eaca":
        raise ValueError("Unexpected ASAS-SN data")
    data = json.loads(raw)["results"]
    h = np.array([r["hjd"] for r in data])
    camera = np.unique([r["camera"] for r in data], return_inverse=True)[1]
    m = np.array([[r["mag"]] for r in data])
    coord = SkyCoord(60.5900180996999, -32.001083702562575, unit="deg")
    loc = EarthLocation.from_geocentric(0, 0, 0, unit="m")
    t = Time(h, format="jd", scale="utc", location=loc)
    # Invert the heliocentric correction before applying the barycentric one.
    for _ in range(2):
        t = Time(
            h - t.light_travel_time(coord, kind="heliocentric").to_value("day"), format="jd", scale="utc", location=loc
        )
    return t.tcb.jd + t.light_travel_time(coord).to_value("day") - REF, m, camera


def write(name, obj):
    (HERE / name).write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n")


def template(p, depth):
    f, a, o, w1, w2 = p
    return {
        "model_type": "TWOGAUSSIANS",
        "frequency": f,
        "reference_time": REF - 2455197.5,
        "geom_model_gaussian2_phase": a,
        "geom_model_gaussian1_phase": a + o,
        "geom_model_gaussian2_sigma": w1,
        "geom_model_gaussian1_sigma": w2,
        "geom_model_gaussian2_depth": depth[0].mean(),
        "geom_model_gaussian1_depth": depth[1].mean(),
        "derived_primary_ecl_phase": a,
    }


def stats(p, b):
    f, a, o, w1, w2 = p
    return [1 / f, REF + a / f, o, w1, w2, *b.mean(axis=1)]


def measure(label, data, blocks):
    t, m, v = data
    y = center(m, v)
    seeds = search(t, y)
    trials = sorted([fit(t, y, v, s) for s in seeds], key=lambda x: x[1])
    candidates = [trial for trial in trials if trial[-1]]
    p, cost, b, _ = candidates[0]
    write("template.json" if label == "infrared" else "optical-template.json", template(p, b))
    rng = np.random.default_rng(488351)
    groups = [np.flatnonzero(blocks == value) for value in np.unique(blocks)]
    samples = []
    failed = 0
    for _ in range(500):
        ix = np.concatenate([groups[k] for k in rng.integers(len(groups), size=len(groups))])
        sub = fit(t[ix], center(m[ix], v[ix]), v[ix], p)
        if sub[-1]:
            samples.append(stats(sub[0], sub[2]))
        else:
            failed += 1
    percentiles = np.percentile(samples, [16, 50, 84], axis=0)
    keys = [
        "period_days",
        "primary_bjd_tcb",
        "secondary_phase_lag",
        "primary_sigma",
        "secondary_sigma",
        "primary_depth",
        "secondary_depth",
    ]
    summary = {
        key: {"fit": value, "p16": lo, "median": mid, "p84": hi}
        for key, value, (lo, mid, hi) in zip(keys, stats(p, b), percentiles.T, strict=True)
    }
    alternatives = []
    for q, r, _, _ in candidates:
        if all(abs(q[0] - z["frequency"]) > 0.2 / np.ptp(t) for z in alternatives):
            alternatives.append({"period_days": 1 / q[0], "frequency": q[0], "sse": r})
    np.savetxt(HERE / f"{label}-draws.csv", samples, header=",".join(keys), comments="", fmt="%.15g", delimiter=",")
    report = {
        "rows": len(t),
        "span_days": float(np.ptp(t)),
        "blocks": len(groups),
        "fits_converged": len(candidates),
        "failed_bootstraps": failed,
        "parameters": summary,
        "depths": b.tolist(),
        "aliases": alternatives[:8],
        "baseline_rms_mag": float(np.sqrt(np.mean(y * y))),
        "fit_rms_mag": float(np.sqrt(cost / y.size)),
    }
    print(label, summary, report["aliases"][:3], flush=True)
    return p, report


def transfer(p, data):
    t, m, v = data
    f, a, d, w1, w2 = p
    z = ((t[:, None] * f - a - [0, d] + 0.5) % 1 - 0.5) / [w1, w2]
    x = center(np.exp(-0.5 * z * z), v)
    y = center(m, v)
    depths = np.linalg.lstsq(x, y, rcond=None)[0]
    result = {"depths": depths.tolist(), "rms_mag": np.sqrt(np.mean((y - x @ depths) ** 2))}
    # Rotate the template as a whole, retaining its shape, sampling, and period.
    shifts = []
    for shift in np.arange(1, 1000) / 1000:
        zz = ((t[:, None] * f - a - [0, d] - shift + 0.5) % 1 - 0.5) / [w1, w2]
        xx = center(np.exp(-0.5 * zz * zz), v)
        depth = np.linalg.lstsq(xx, y, rcond=None)[0]
        shifts.append(np.sqrt(np.mean((y - xx @ depth) ** 2)))
    result["phase_shifts_as_good"] = int(np.count_nonzero(np.array(shifts) <= result["rms_mag"]))
    return result


def flux_ratio(a):
    loss = 1 - 10 ** (-0.4 * np.asarray(a)[..., 5:7])
    return loss[..., 1] / loss[..., 0]


def compare(ir, op, pi, po, ri, ro):
    # Anchor both clocks to the nearest primary eclipse at the midpoint of the optical span.
    midpoint = (op[0].min() + op[0].max()) / 2
    cycle = int(np.rint(midpoint * pi[0] - pi[1]))

    def metrics(label, sol, report):
        draws = np.loadtxt(HERE / f"{label}-draws.csv", delimiter=",", skiprows=1)
        val = np.array([row["fit"] for row in report["parameters"].values()])
        clock = REF + (sol[1] + cycle) / sol[0]
        epochs = draws[:, 1] + cycle * draws[:, 0]
        ratio = flux_ratio(draws)
        summary = {
            "primary_epoch": clock,
            "primary_epoch_p16_p84": np.percentile(epochs, [16, 84]).tolist(),
            "flux_ratio": flux_ratio(val),
            "flux_ratio_p16_p84": np.percentile(ratio, [16, 84]).tolist(),
        }
        return summary, epochs, ratio

    a, ti, fi = metrics("infrared", pi, ri)
    b, to, fo = metrics("optical", po, ro)
    # Combine independent survey draws using the Cartesian product.
    diff = (to[:, None] - ti[None, :]) * 1440
    ratio = fi[:, None] / fo[None, :]
    comparison = {
        "cycle": cycle,
        "infrared": a,
        "optical": b,
        "optical_minus_infrared_min": (b["primary_epoch"] - a["primary_epoch"]) * 1440,
        "timing_difference_p16_p84_min": np.percentile(diff, [16, 84]).tolist(),
        "infrared_over_optical": a["flux_ratio"] / b["flux_ratio"],
        "infrared_over_optical_p16_p84": np.percentile(ratio, [16, 84]).tolist(),
    }
    for label, data, seed, blocks in [
        ("optical", op, po, np.cumsum(np.r_[0, np.diff(op[0]) > 60])),
        ("infrared", ir, pi, ir[2]),
    ]:
        t, m, v = data
        ratios = []
        for k in np.unique(blocks):
            ix = blocks != k
            q, _, depth, success = fit(t[ix], center(m[ix], v[ix]), v[ix], seed)
            if not success:
                raise RuntimeError(f"Deletion {k} did not converge")
            ratios.append(flux_ratio(stats(q, depth)))
        comparison[label]["deletion_count"] = len(ratios)
        comparison[label]["deletion_flux_ratio_range"] = [min(ratios), max(ratios)]
    return comparison


def main():
    ir = load()
    op = optical()
    pi, ri = measure("infrared", ir, ir[2])
    po, ro = measure("optical", op, np.floor(op[0]))
    summary = {
        "comparison": compare(ir, op, pi, po, ri, ro),
        "infrared": ri,
        "optical": ro,
        "infrared_to_optical": transfer(pi, op),
        "optical_to_infrared": transfer(po, ir),
    }
    write("results.json", summary)
    print("Cross survey", summary["infrared_to_optical"], summary["optical_to_infrared"])


if __name__ == "__main__":
    main()
