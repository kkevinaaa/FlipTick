"""Explicit RTC bring-up: host time sync, bounded readout, MCU-reset retention.

Run with the PlatformIO Python (pyserial installed). Time source is the PC clock,
not an independently verified network reference. Never tests full power removal.
"""
import datetime as dt
import json
from pathlib import Path
import re
import sys
import time

import serial

LOGS = Path(__file__).resolve().parents[1] / "logs"
LOGS.mkdir(exist_ok=True)
port = sys.argv[1] if len(sys.argv) > 1 else "COM11"
tag = sys.argv[2] if len(sys.argv) > 2 else "20261206_rtc"
observe_only = len(sys.argv) > 3 and sys.argv[3] == "--observe"
if not re.fullmatch(r"[a-zA-Z0-9_-]+", tag):
    raise ValueError("invalid log tag")
transcript = []


def connect():
    connection = serial.Serial(port, 115200, timeout=0.2)
    connection.dtr = False
    connection.rts = False
    return connection


def collect(connection, seconds, phase):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        line = connection.readline().decode("utf-8", errors="replace").strip()
        if line:
            transcript.append((phase, time.monotonic(), line))


def bcd(value):
    if value & 15 > 9 or value >> 4 > 9:
        raise ValueError("invalid BCD")
    return (value >> 4) * 10 + (value & 15)


def parse(phase):
    records = []
    for label, host, line in transcript:
        match = re.fullmatch(r"RTC ms=(\d+) raw=([0-9A-F]{20}) OS=(\d) STOP=(\d) CAP12p5=(\d) PM=(\d)", line)
        if label != phase or not match:
            continue
        raw = bytes.fromhex(match[2])
        if raw[0] & 8:
            raise ValueError("unexpected 12h mode")
        calendar = dt.datetime(2000 + bcd(raw[9]), bcd(raw[8] & 31), bcd(raw[6] & 63),
                               bcd(raw[5] & 63), bcd(raw[4] & 127), bcd(raw[3] & 127))
        records.append(dict(ms=int(match[1]), host=host, time=calendar.isoformat(),
                            os=int(match[3]), stop=int(match[4]), cap=int(match[5]), pm=int(match[6])))
    return records


try:
    with connect() as connection:
        collect(connection, 2, "before_set")
        if observe_only:
            print("READ-ONLY baseline:", [s for p, _, s in transcript if p == "before_set" and s.startswith("RTC ms=")], flush=True)
            print("Motion observation started; no RTC configuration or time writes.", flush=True)
        else:
            epoch = int(time.time())
            print("Setting RTC from PC, Beijing:", dt.datetime.fromtimestamp(epoch, dt.timezone(dt.timedelta(hours=8))).isoformat(), flush=True)
            connection.write(f"t{epoch}\n".encode("ascii"))
            collect(connection, 4, "settle")
        collect(connection, 32, "run")
        print("First 32 seconds captured; checking another 33 seconds.", flush=True)
        collect(connection, 33, "run")
    # Opening this board's serial connection has caused USB_UART_CHIP_RESET.
    # Capture ROM output to establish whether this particular reopen reset MCU.
    if not observe_only:
        with connect() as connection:
            connection.write(b"r")
            collect(connection, 6, "reopen")
finally:
    (LOGS / f"{tag}_run.txt").write_text("\n".join(f"[{p}] {s}" for p, _, s in transcript) + "\n", encoding="utf-8")

run = parse("run")
reopen = parse("reopen")
if len(run) < 60 or (not observe_only and not reopen):
    raise RuntimeError("insufficient RTC records")
times = [dt.datetime.fromisoformat(r["time"]) for r in run]
steps = [(b - a).total_seconds() for a, b in zip(times, times[1:])]
rtc_elapsed = (times[-1] - times[0]).total_seconds()
mcu_elapsed = (run[-1]["ms"] - run[0]["ms"]) / 1000
reset_seen = any(p == "reopen" and "USB_UART_CHIP_RESET" in s for p, _, s in transcript)
retention_step = (dt.datetime.fromisoformat(reopen[0]["time"]) - times[-1]).total_seconds() if reopen else None
result = dict(samples=len(run), first=run[0], last=run[-1], rtc_elapsed_s=rtc_elapsed,
              mcu_elapsed_s=mcu_elapsed, step_min_s=min(steps), step_max_s=max(steps),
              minute_rollover=any(a.minute != b.minute for a, b in zip(times, times[1:])),
              all_flags_ok=all(r["os"] == 0 and r["stop"] == 0 and r["cap"] == 1 and r["pm"] == 7 for r in run + reopen),
              observe_only=observe_only, baseline=parse("before_set"),
              mcu_reset_observed=reset_seen, reopen_first=reopen[0] if reopen else None, retention_step_s=retention_step,
              rtc_read_failures=sum("RTC READ FAIL" in s for _, _, s in transcript),
              set_ack=any("RTC SET write_ok=1" in s for _, _, s in transcript))
result["passed"] = (result["set_ack"] and result["all_flags_ok"] and result["rtc_read_failures"] == 0
                    and min(steps) >= 0 and max(steps) <= 2 and abs(rtc_elapsed - mcu_elapsed) < 1.1
                    and result["minute_rollover"] and reset_seen and 0 <= retention_step <= 5)
if observe_only:
    xyz = []
    for phase, _, line in transcript:
        match = re.match(r"XYZ_g=([+-]?[\d.]+),([+-]?[\d.]+),([+-]?[\d.]+)", line)
        if phase == "run" and match:
            xyz.append(tuple(float(v) for v in match.groups()))
    result["xyz_samples"] = len(xyz)
    result["xyz_ranges_g"] = [[min(v[i] for v in xyz), max(v[i] for v in xyz)] for i in range(3)] if xyz else []
    result["resets_during_run"] = sum(p == "run" and "ESP-ROM:" in s for p, _, s in transcript)
    result["passed"] = (result["all_flags_ok"] and result["rtc_read_failures"] == 0
                        and min(steps) >= 0 and max(steps) <= 2 and abs(rtc_elapsed - mcu_elapsed) < 1.1
                        and result["resets_during_run"] == 0)
(LOGS / f"{tag}_summary.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
print(json.dumps(result, indent=2), flush=True)
if not result["passed"]:
    raise SystemExit(1)
