"""Reproduce descriptive checks of this session; raw files are read-only.

Run with Python + NumPy. session.json is authoritative for accepted attempts.
Rows are serial samples nested within trials, not independent repetitions.
"""
import csv
import hashlib
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(__file__).resolve().parent


def read_json(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def read_csv(name):
    path = ROOT / name
    assert path.stat().st_size < 2_000_000 and not path.is_symlink()
    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream, strict=True))
    assert len(rows) < 100_000
    return rows


manifest = []
for path in sorted(ROOT.iterdir()):
    if path.is_file():
        assert path.stat().st_size < 4_000_000 and not path.is_symlink()
        manifest.append(dict(file=path.name, bytes=path.stat().st_size,
                             sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
(OUT / "input_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

results = []
for trial in read_json("session.json")["trials"]:
    if not trial["accepted"]:
        continue
    stem = trial["file_stem"]
    rows = read_csv(stem + "_samples.csv")
    edges = read_csv(stem + "_edges.csv")
    detail = read_json(stem + "_details.json")
    t = np.array([int(r["t_us"]) for r in rows]) / 1e6
    raw = np.array([[int(r[k]) for k in ("raw_x", "raw_y", "raw_z")] for r in rows])
    xyz = raw / 4096.0
    norm = np.linalg.norm(xyz, axis=1)
    steps = np.linalg.norm(np.diff(xyz, axis=0), axis=1)
    assert np.allclose(norm, [float(r["magnitude_g"]) for r in rows])
    assert np.array_equal([int(r["seq"]) for r in rows], np.arange(len(rows)))
    assert np.all(np.diff(t) > 0)
    end = detail["device_END"]
    assert len(rows) == end["samples_sent"]
    # A time-weighted step RMS is NOT used: report only windows with no >8ms gap.
    # 20 differences ~102ms at the observed rate. Missing intervals remain excluded.
    windows = np.lib.stride_tricks.sliding_window_view(steps, 20)
    gaps = np.lib.stride_tricks.sliding_window_view(np.diff(t), 20)
    rms = np.sqrt(np.mean(windows ** 2, axis=1))
    rms = rms[np.max(gaps, axis=1) <= 0.008]
    e1 = [(int(e["t_us"]), int(e["level"])) for e in edges if int(e["gpio"]) == 1]
    e2 = [(int(e["t_us"]), int(e["level"])) for e in edges if int(e["gpio"]) == 10]
    same = len(e1) == len(e2) and all(a[1] == b[1] for a, b in zip(e1, e2))
    assert sum(e[1] for e in e1) == end["irq1_rises"]
    assert sum(e[1] for e in e2) == end["irq2_rises"]
    fault_t = [int(f.split(",")[2]) / 1e6 for f in detail["faults"]]
    peak = int(np.argmax(norm))
    result = dict(action=trial["action"], repetition=trial["repetition"], attempt=trial["attempt"],
        samples=len(rows), hz=trial["observed_hz"], i2c_errors=end["i2c_errors"],
        edge_drops=end["edge_drops"], parse_errors=trial["parse_errors"],
        gap_max_ms=float(np.diff(t).max()*1000),
        norm_mean_g=float(norm.mean()), norm_peak_g=float(norm.max()),
        norm_p99_g=float(np.quantile(norm,.99)), step_p95_g=float(np.quantile(steps,.95)),
        step_peak_g=float(steps.max()), window_step_rms_peak_g=float(rms.max()),
        step_above_0p1_fraction=float(np.mean(steps > .1)),
        angle_deg=trial["start_end_vector_angle_deg"],
        int1_rises=end["irq1_rises"], int2_rises=end["irq2_rises"],
        all_edge_levels_match=same,
        all_edge_pair_max_us=max((abs(a[0]-b[0]) for a,b in zip(e1,e2)),default=0) if same else None,
        overrun_flag_fraction=float(np.mean([bool(int(r["status"]) & 0xf0) for r in rows])),
        near_clip_samples=int(np.sum(np.max(np.abs(raw),axis=1)>=32700)),
        peak_time_s=float(t[peak]),
        peak_nearest_i2c_error_s=min((abs(t[peak]-ft) for ft in fault_t),default=None))
    results.append(result)

with (OUT / "trial_checks.csv").open("w",encoding="utf-8-sig",newline="") as stream:
    writer=csv.DictWriter(stream,fieldnames=list(results[0]))
    writer.writeheader(); writer.writerows(results)
print(json.dumps(results, indent=2))
