"""Guided dual-INT acquisition. Raw serial + per-attempt CSV are never overwritten."""
import argparse
import csv
import hashlib
import json
import math
import re
import subprocess
import statistics
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

PLAN = [
    ("still", "静置", "放稳后不碰设备，保持约 10 秒。三组可换不同放置方向。"),
    ("tap", "轻拍", "先静置 2 秒；轻拍一次，等恢复平稳约 2 秒后停止。"),
    ("flip", "翻面", "先静置 2 秒；翻转约 90° 到另一面，放稳 2 秒后停止。"),
    ("gentle_shake", "轻摇晃", "先保持平稳 2 秒；轻摇约 2–3 秒，恢复平稳 2 秒后停止。"),
    ("strong_shake", "大幅度摇晃", "先保持平稳 2 秒；较大幅度摇晃约 2–3 秒，恢复平稳 2 秒后停止。不要拉扯接线。"),
]
SHAKE_PLAN = [
    ("table_shake", "桌上滑动摇晃", "设备保持接触桌面：先静置2秒；水平往复滑动摇晃约3秒，不抬起、不敲桌；停稳2秒后按空格结束。"),
    ("air_shake", "空中摇晃", "手持离开桌面：先尽量保持不动2秒；按自然习惯往复摇晃约3秒；保持空中不动2秒后按空格结束，不把落桌混进记录。"),
]
CALIBRATION_PATH = Path(__file__).resolve().parents[3] / "firmware/src/config/MotionCalibration.h"
def read_calibration():
    text = CALIBRATION_PATH.read_text(encoding="utf-8")
    def values(name):
        return [float(x.strip().rstrip("f")) for x in re.search(name+r"\[3\]\s*=\s*\{([^}]+)",text)[1].split(",")]
    return dict(source=re.search(r'kSource = "([^"]+)"',text)[1],bias=values("kBias"),scale=values("kScale"))
CALIBRATION = read_calibration()
SAMPLE_FIELDS = ["device_trial", "seq", "t_us", "read_us", "raw_x", "raw_y", "raw_z",
                 "status", "aoi1_src", "int1", "int2", "irq1_rises", "irq2_rises", "edge_drops",
                 "x_g", "y_g", "z_g", "magnitude_g", "step_g", "host_rx_ns", "cal_x_g", "cal_y_g", "cal_z_g", "cal_magnitude_g", "cal_step_g"]
EDGE_FIELDS = ["device_trial", "t_us", "gpio", "level", "host_rx_ns"]


def percentile(values, fraction):
    if not values:
        return None
    values = sorted(values)
    pos = (len(values) - 1) * fraction
    lo = int(pos)
    return values[lo] + (values[min(lo + 1, len(values) - 1)] - values[lo]) * (pos - lo)


class Trial:
    def __init__(self, folder, index, repetition, attempt, device_trial, initial):
        self.folder, self.index, self.repetition = folder, index, repetition
        self.attempt, self.device_trial, self.initial = attempt, device_trial, initial
        self.samples, self.edges, self.faults = [], [], []
        self.end = None
        self.parse_errors = 0
        self.closed = False
        stem = f"{index + 1:02d}_{PLAN[index][0]}_r{repetition}_a{attempt:02d}"
        self.stem = stem
        self.sf = (folder / f"{stem}_samples.csv").open("x", newline="", encoding="utf-8")
        self.ef = (folder / f"{stem}_edges.csv").open("x", newline="", encoding="utf-8")
        self.sw = csv.DictWriter(self.sf, SAMPLE_FIELDS); self.sw.writeheader()
        self.ew = csv.DictWriter(self.ef, EDGE_FIELDS); self.ew.writeheader()

    def ingest(self, line):
        parts = line.split(",")
        if parts[0] not in ("S", "E", "F", "#END"):
            return
        try:
            if int(parts[1]) != self.device_trial:
                raise ValueError("unexpected trial ID")
            if parts[0] == "S":
                if len(parts) != 15:
                    raise ValueError("sample field count")
                row = dict(zip(SAMPLE_FIELDS[:14], map(int, parts[1:])))
                if self.samples and (row["seq"] <= self.samples[-1]["seq"] or
                                     row["t_us"] <= self.samples[-1]["t_us"]):
                    raise ValueError("nonmonotonic sample")
                if not all(-32768 <= row[k] <= 32767 for k in ("raw_x", "raw_y", "raw_z")):
                    raise ValueError("raw range")
                xyz = [row[k] / 4096 for k in ("raw_x", "raw_y", "raw_z")]
                row.update(zip(("x_g", "y_g", "z_g"), xyz))
                row["magnitude_g"] = math.sqrt(sum(v * v for v in xyz))
                row["step_g"] = (math.sqrt(sum((row[k] - self.samples[-1][k]) ** 2
                                              for k in ("x_g", "y_g", "z_g")))
                                 if self.samples else "")
                cal=[(v-CALIBRATION["bias"][i])/CALIBRATION["scale"][i] for i,v in enumerate(xyz)]
                row.update(zip(("cal_x_g","cal_y_g","cal_z_g"),cal))
                row["cal_magnitude_g"]=math.sqrt(sum(v*v for v in cal))
                row["cal_step_g"]=math.sqrt(sum((row[k]-self.samples[-1][k])**2 for k in ("cal_x_g","cal_y_g","cal_z_g"))) if self.samples else ""
                row["host_rx_ns"] = time.monotonic_ns()
                self.samples.append(row); self.sw.writerow(row)
                if len(self.samples) % 40 == 0: self.sf.flush(); self.ef.flush()
            elif parts[0] == "E":
                if len(parts) != 5 or int(parts[3]) not in (1, 10) or int(parts[4]) not in (0, 1):
                    raise ValueError("edge format")
                row = dict(zip(EDGE_FIELDS[:4], map(int, parts[1:])))
                row["host_rx_ns"] = time.monotonic_ns()
                self.edges.append(row); self.ew.writerow(row)
            elif parts[0] == "F":
                self.faults.append(line)
            else:
                if len(parts) != 9: raise ValueError("end format")
                self.end = dict(zip(("device_trial", "duration_us", "samples_sent", "i2c_errors",
                                     "edge_drops", "irq1_rises", "irq2_rises"), map(int, parts[1:8])))
                self.end["reason"] = parts[8]
        except (ValueError, IndexError):
            self.parse_errors += 1

    def finish(self, reason="manual"):
        if not self.closed:
            self.sf.close(); self.ef.close(); self.closed = True
        rows = self.samples
        dt = [b["t_us"] - a["t_us"] for a, b in zip(rows, rows[1:])]
        mag = [r["magnitude_g"] for r in rows]
        step = [r["step_g"] for r in rows if r["step_g"] != ""]
        r1 = [r["t_us"] for r in self.edges if r["gpio"] == 1 and r["level"] == 1]
        r2 = [r["t_us"] for r in self.edges if r["gpio"] == 10 and r["level"] == 1]
        # Sequential pairing is descriptive only; never estimates physical pin propagation delay.
        paired = [abs(a - b) for a, b in zip(r1, r2)] if len(r1) == len(r2) else []
        warnings = []
        if not self.end: warnings.append("missing_END_or_disconnect")
        if len(rows) < 400: warnings.append("less_than_2s_at_200Hz")
        if self.parse_errors: warnings.append("serial_parse_errors")
        if self.end:
            if self.end["samples_sent"] != len(rows): warnings.append("serial_sample_loss")
            if self.end["i2c_errors"]: warnings.append("i2c_errors")
            if self.end["edge_drops"]: warnings.append("ISR_queue_overflow")
            if len(r1) != self.end["irq1_rises"] or len(r2) != self.end["irq2_rises"]:
                warnings.append("serial_edge_loss")
            if self.end["reason"] != "manual": warnings.append("automatic_stop")
        if any(r["status"] & 0xF0 for r in rows): warnings.append("sensor_overrun_flag")
        if rows and all(r["status"] == 255 for r in rows): warnings.append("status_always_FF_needs_check")
        clipped = sum(any(abs(r[k]) >= 32700 for k in ("raw_x", "raw_y", "raw_z")) for r in rows)
        if clipped: warnings.append("near_range_limit")
        if dt and max(dt) > 15000: warnings.append("sample_gap_over_15ms")
        if dt and not 180 <= 1e6 / statistics.mean(dt) <= 220:
            warnings.append("observed_rate_outside_180_220Hz")
        if not r1 and not r2: warnings.append("no_INT_edges_not_proof_of_wiring")
        if len(r1) != len(r2) or any(d > 5000 for d in paired): warnings.append("INT_outputs_differ")
        if any(self.initial): warnings.append("INT_high_at_BEGIN")
        baseline = [r for r in rows if r["t_us"] < 2000000]
        ending = [r for r in rows if rows and r["t_us"] >= rows[-1]["t_us"] - 2000000]
        baseline_vector = [statistics.mean(r[k] for r in baseline) for k in ("x_g", "y_g", "z_g")] if baseline else []
        ending_vector = [statistics.mean(r[k] for r in ending) for k in ("x_g", "y_g", "z_g")] if ending else []
        angle = None
        if baseline_vector and ending_vector:
            denominator = math.sqrt(sum(v*v for v in baseline_vector) * sum(v*v for v in ending_vector))
            if denominator > .01:
                cosine = sum(a*b for a,b in zip(baseline_vector,ending_vector)) / denominator
                angle = math.degrees(math.acos(max(-1, min(1, cosine))))
        summary = {"action": PLAN[self.index][0], "repetition": self.repetition,
                   "attempt": self.attempt, "file_stem": self.stem, "accepted": False,
                   "complete": self.end is not None, "stop_reason": reason, "samples": len(rows),
                   "duration_s": self.end["duration_us"] / 1e6 if self.end else None,
                   "observed_hz": (1e6 / statistics.mean(dt)) if dt else None,
                   "gap_max_ms": max(dt) / 1000 if dt else None,
                   "magnitude_mean_g": statistics.mean(mag) if mag else None,
                   "magnitude_std_g": statistics.pstdev(mag) if mag else None,
                   "magnitude_min_g": min(mag) if mag else None,
                   "magnitude_max_g": max(mag) if mag else None,
                   "step_p95_g": percentile(step, .95), "step_max_g": max(step) if step else None,
                   "irq1_rises": len(r1), "irq2_rises": len(r2),
                   "paired_ISR_time_diff_max_us": max(paired) if paired else None,
                   "near_clip_samples": clipped, "parse_errors": self.parse_errors,
                   "start_end_vector_angle_deg": angle,
                   "warnings": ";".join(warnings)}
        calibrated_mag=[r["cal_magnitude_g"] for r in rows]
        summary["cal_deviation_max_g"]=max((abs(v-1) for v in calibrated_mag),default=None)
        summary["cal_step_max_g"]=max((r["cal_step_g"] for r in rows if r["cal_step_g"]!=""),default=None)
        for axis in ("x", "y", "z"):
            summary[f"{axis}_mean_g"] = statistics.mean(r[f"{axis}_g"] for r in rows) if rows else None
            summary[f"baseline_{axis}_g"] = statistics.mean(r[f"{axis}_g"] for r in baseline) if baseline else None
        (self.folder / f"{self.stem}_details.json").write_text(
            json.dumps({"summary": summary, "initial_INT": self.initial, "device_END": self.end,
                        "faults": self.faults}, ensure_ascii=False, indent=2), encoding="utf-8")
        return summary


def save_reports(folder, summaries, metadata):
    (folder / "session.json").write_text(json.dumps({"metadata": metadata, "trials": summaries},
        ensure_ascii=False, indent=2), encoding="utf-8")
    if not summaries: return
    with (folder / "summary.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, summaries[0].keys()); writer.writeheader(); writer.writerows(summaries)
    accepted = [s for s in summaries if s["accepted"]]
    lines = ["# 双路 INT 动作采集汇总", "", f"已保留 {len(accepted)}/{len(PLAN)*3} 组；所有重采尝试仍保留原始文件。", "",
             "|动作|组|样本|实际 Hz|校正合量偏离最大 g|校正步间变化最大 g|INT1/INT2 上升沿|检查标记|",
             "|---|---|---|---|---|---|---|---|"]
    def fmt(v): return "—" if v is None else f"{v:.3f}"
    for s in accepted:
        lines.append(f"|{s['action']}|{s['repetition']}|{s['samples']}|{fmt(s['observed_hz'])}|"
                     f"{fmt(s['cal_deviation_max_g'])}|{fmt(s['cal_step_max_g'])}|"
                     f"{s['irq1_rises']}/{s['irq2_rises']}|{s['warnings'] or '无记录异常'}|")
    lines += ["", "XYZ原值及cal_*校正值并存，识别分析使用cal_*；合量含重力，步间变化包含旋转，不等同于去重力线性加速度。",
              "200 Hz、±8g、AOI1 高通 1 Hz、探索阈值 0.256g；两路路由同一事件。",
              "中断阈值按每轴比较，会随动作方向改变；不把任一轴固定为静息方向。",
              "200 Hz 仍可能漏掉短促敲击峰值；状态位、丢样、近饱和应先审查，不能据此宣布最终阈值或深睡唤醒通过。",
              "ISR 时间差含软件响应与读取误差，仅用于粗略配对，不是芯片引脚延迟测量。",
              "首尾方向夹角取前后各 2 秒平均向量；只有按引导保持平稳时才有姿态意义，非自动静止检测结果。",
              "三组是探索性样本；尚未自动分类，也不输出未经验证的最终动作阈值。"]
    (folder / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


class Link:
    def __init__(self, port, raw):
        import serial
        self.serial = serial.Serial()
        self.serial.port = port; self.serial.baudrate = 115200
        self.serial.timeout = 0; self.serial.write_timeout = 1
        self.serial.dtr = False; self.serial.rts = False
        self.serial.open()
        self.buffer = bytearray(); self.raw = raw

    def send(self, command): self.serial.write(command.encode("ascii"))

    def lines(self):
        chunk = self.serial.read(max(1, self.serial.in_waiting))
        if chunk: self.raw.write(chunk); self.buffer.extend(chunk)
        if len(self.buffer) > 131072: raise RuntimeError("串口数据缺少换行，停止以保留证据")
        result = []
        while b"\n" in self.buffer:
            line, _, rest = self.buffer.partition(b"\n"); self.buffer = bytearray(rest)
            result.append(line.rstrip(b"\r").decode("utf-8", errors="replace"))
        return result


def run(port, output):
    import msvcrt
    started = datetime.now(timezone(timedelta(hours=8))).strftime("%Y%m%d_%H%M%S_%f")
    folder = output / started; folder.mkdir(parents=True, exist_ok=False)
    summaries, metadata = [], {"port": port, "started_beijing": started, "plan": PLAN, "calibration":CALIBRATION, "calibration_header_sha256":hashlib.sha256(CALIBRATION_PATH.read_bytes()).hexdigest()}
    experiment = Path(__file__).resolve().parents[1]
    metadata["source_sha256"] = {p: hashlib.sha256((experiment / p).read_bytes()).hexdigest()
        for p in ("src/int_capture.cpp", "include/capture_config.h", "platformio.ini", "tools/capture.py")}
    active = None; link = None; stage = "handshake"; position = 0; attempt = 0
    pending_since = 0.0; capture_since = 0.0; last_progress = 0.0; last_rx = time.monotonic()
    print(f"\n数据目录：{folder}\n空格：开始/结束；N：保留本组继续；R：重采；Q：结束。")
    print("把模块固定在不导电的小支架上，避免碰到针脚或拉扯杜邦线；关闭其他串口监视器。")

    def prompt():
        index, rep = divmod(position, 3)
        print(f"\n[{position+1}/{len(PLAN)*3}] {PLAN[index][1]} 第 {rep+1}/3 组：{PLAN[index][2]}")
        print("准备好后按空格开始。")

    with (folder / "serial_raw.log").open("xb", buffering=0) as raw:
        try:
            link = Link(port, raw)
            link.send("ei") # Reapply and log configuration before every session.
            deadline = time.monotonic() + 8; next_query = time.monotonic() + 1
            while True:
                now = time.monotonic()
                for line in link.lines():
                    last_rx = now
                    if line.startswith("#META,"):
                        meta = json.loads(line[6:])
                        if stage not in ("handshake", "ready", "review", "done"):
                            raise RuntimeError("采集中收到设备启动/配置消息，当前组判为中断")
                        if meta.get("schema") != 1 or meta.get("ready") != 1 or meta.get("counts_per_g") != 4096:
                            raise RuntimeError("设备固件/身份/配置未通过，请先烧录 dual_int_capture 并检查接线")
                        metadata["device"] = meta
                        if stage == "handshake": stage = "ready"; prompt()
                        save_reports(folder, summaries, metadata)
                    elif line.startswith("#BEGIN,"):
                        if stage != "starting": raise RuntimeError("收到非预期开始标记")
                        parts = line.split(","); index, rep = divmod(position, 3)
                        active = Trial(folder, index, rep+1, attempt, int(parts[1]), list(map(int,parts[2:4])))
                        stage = "capturing"; capture_since = now; last_progress = now
                        print("开始记录：先保持静止 2 秒……")
                    elif line.startswith("#ERROR"):
                        raise RuntimeError(line)
                    elif active:
                        active.ingest(line)
                        if active.end:
                            summary = active.finish(); summaries.append(summary); active = None; stage = "review"
                            save_reports(folder, summaries, metadata)
                            print(f"\n本组已保存：{summary['samples']} 点；INT1/2 上升沿 "
                                  f"{summary['irq1_rises']}/{summary['irq2_rises']}。")
                            print("检查标记：" + (summary["warnings"] or "无记录异常"))
                            print("N 保留并进入下一组；R 重采（原数据保留）；Q 退出。")
                if stage == "handshake":
                    if now > deadline: raise RuntimeError("未收到采集固件应答：检查端口、烧录环境及 USB")
                    if now >= next_query: link.send("?"); next_query = now + 1
                if stage in ("starting", "stopping") and now - pending_since > 5:
                    raise RuntimeError("开始/结束应答超时，本组不会标记成功")
                if stage == "capturing":
                    if now - last_rx > 3: raise RuntimeError("采集串口超过 3 秒无数据，当前组判为中断")
                    if now - last_progress >= 2:
                        elapsed = now - capture_since
                        print(f"记录中 {elapsed:.0f}s，{len(active.samples)} 点。" +
                              ("现在做动作，结束后静止 2 秒再按空格。" if elapsed < 4 and PLAN[position//3][0]!="still" else "空格结束。"))
                        last_progress = now
                if msvcrt.kbhit():
                    key = msvcrt.getwch().lower()
                    if key in ("\x00", "\xe0"): msvcrt.getwch(); continue
                    if key == "q": break
                    if key == " " and stage == "ready":
                        attempt += 1; stage = "starting"; pending_since = now; link.send("b")
                    elif key == " " and stage == "capturing" and now - capture_since > .5:
                        stage = "stopping"; pending_since = now; link.send("e")
                    elif key == "n" and stage == "review":
                        summaries[-1]["accepted"] = True; position += 1
                        save_reports(folder, summaries, metadata)
                        if position == len(PLAN)*3: stage = "done"; print(f"\n{len(PLAN)*3} 组完成。CSV 与 report.md 已保存。"); break
                        stage = "ready"; prompt()
                    elif key == "r" and stage == "review": stage = "ready"; prompt()
                time.sleep(.003)
        except KeyboardInterrupt:
            print("\n用户中止，保留已收数据。")
        finally:
            if link:
                try:
                    link.send("e")
                    until = time.monotonic() + 1
                    while active and time.monotonic() < until:
                        for line in link.lines(): active.ingest(line)
                        if active.end: break
                        time.sleep(.01)
                except Exception: pass
                link.serial.close()
            if active: summaries.append(active.finish("interrupted"))
            save_reports(folder, summaries, metadata)
            print(f"\n数据已保存：{folder}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    global PLAN
    parser.add_argument("--plan",choices=["original","shake"],default="original")
    parser.add_argument("--prepare",action="store_true",help="临时烧录采集固件，退出后恢复lab_debug")
    parser.add_argument("--port")
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parents[1] / "captures")
    args = parser.parse_args()
    if args.plan=="shake": PLAN=SHAKE_PLAN
    from serial.tools import list_ports
    ports = list(list_ports.comports())
    port = args.port
    if not port:
        candidates = [p for p in ports if p.vid == 0x303A]
        if len(candidates) == 1: port = candidates[0].device
        else:
            print("当前串口：" + ", ".join(f"{p.device} ({p.description})" for p in ports))
            port = input("请输入 ESP32-C3 的 COM 端口：").strip()
    if not port: raise SystemExit("没有选择端口")
    if not args.prepare:
        run(port, args.output)
        return
    root=Path(__file__).resolve().parents[3]
    experiment=Path(__file__).resolve().parents[1]
    def pio(project,env,upload=False):
        command=[sys.executable,"-m","platformio","run","-d",str(project),"-e",env]
        if upload:command += ["-t","upload","--upload-port",port]
        subprocess.run(command,check=True)
    print("将临时使用200Hz ±8g采集固件，暂停网页；退出后恢复lab_debug。NVS参数和绑定保留。")
    pio(root/"firmware","lab_debug")
    pio(experiment,"dual_int_capture")
    from urllib.request import Request,urlopen
    from urllib.error import URLError
    try:
        with urlopen("http://localhost:8767/api/identity",timeout=2) as response: identity=json.load(response)
        if identity.get("app")=="fliptick-lab-v1":
            with urlopen(Request("http://localhost:8767/api/disconnect",data=b"{}",headers={"Content-Type":"application/json"}),timeout=3):pass
    except URLError:pass
    try:
        pio(experiment,"dual_int_capture",True)
        run(port,args.output)
    finally:
        print("正在恢复lab_debug……")
        pio(root/"firmware","lab_debug",True)
        print("已恢复产品测试固件，可在网页重新连接。")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\n采集停止：{exc}", file=sys.stderr)
        raise SystemExit(1)
