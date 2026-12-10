"""SC7 light-sleep hardware runner; pyserial only. Never toggles reset lines."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import time
import serial

ROOT = Path(__file__).resolve().parents[1]

def connect(port):
    s = serial.Serial(port=None, baudrate=115200, timeout=.15, write_timeout=1)
    s.dtr = False
    s.rts = False
    s.port = port
    s.open()
    return s

def run_trial(port, command, label, out):
    rows = []
    start = time.monotonic()
    s = connect(port)
    s.reset_input_buffer()
    s.write(command.encode('ascii'))
    replay = False
    replay_rows = []
    last_query = 0
    complete = False
    path = out / (datetime.now().strftime('%H%M%S_%f') + '_' + label + '.json')
    try:
        while time.monotonic() - start < 25:
            try:
                if s is None:
                    s = connect(port)
                line = s.readline().decode('utf-8', errors='replace').strip()
                if line:
                    rows.append({'host_s': round(time.monotonic()-start, 6), 'line': line})
                    print(line, flush=True)
                    if line.startswith('ARM,') and not replay:
                        print('>>> 自动轮，无需人手动作。' if command in ('t','g','e') else
                              '>>> 等 1 秒，然后执行本轮动作；静置轮请不要碰设备。', flush=True)
                    if line == 'REPORT_BEGIN':
                        replay = True
                        replay_rows = []
                    elif line == 'REPORT_END':
                        if replay and any(x.startswith('END,') for x in replay_rows):
                            complete = True
                            break
                        replay = False
                    elif replay:
                        replay_rows.append(line)
                elapsed = time.monotonic() - start
                # Wait beyond the 8 s deadline + configuration before asking for RAM replay.
                if elapsed > 12 and elapsed - last_query > 2:
                    s.close()
                    s = connect(port)
                    s.write(b'?')
                    last_query = elapsed
            except (serial.SerialException, OSError) as exc:
                rows.append({'host_s': round(time.monotonic()-start, 6), 'serial_error': str(exc)})
                if s:
                    s.close()
                s = None
                time.sleep(.3)
    finally:
        if s:
            s.close()
        result = dict(label=label, command=command, complete=complete,
                      replay=replay_rows, events=rows)
        path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        print('SAVED ' + str(path), flush=True)
    return result

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', default='COM7')
    ap.add_argument('--command', choices=['t', 'b', 'd', 'g', 'e'], default='t')
    ap.add_argument('--count', type=int, default=1)
    ap.add_argument('--label', default='timer')
    ap.add_argument('--guided', action='store_true')
    ap.add_argument('--out', type=Path)
    args = ap.parse_args()
    out = args.out or ROOT / 'logs' / ('light_sleep_' + datetime.now().strftime('%Y%m%d_%H%M%S'))
    out.mkdir(parents=True, exist_ok=True)
    if args.guided:
        plan = [('tap', 'b', '轻敲一次，随后静置'), ('flip', 'b', '正常速度翻到另一面，随后静置')] * 3
        plan += [('deadline_tap', 'd', '轻敲一次；观察提前醒来后仍在原定 8 秒到点')]
        print('SC7 浅睡测试：每轮按回车准备，看到 ARM 后等 1 秒再做动作。')
        print('b 轮最多睡 5 秒；d 轮保持最初 8 秒期限。没有 ARM 时不要操作。')
        for i, (label, cmd, action) in enumerate(plan, 1):
            input(f'\n第 {i}/{len(plan)} 轮：{action}。放稳设备后按回车。')
            result = run_trial(args.port, cmd, f'{i:02d}_{label}', out)
            note = input('本轮动作是否完成？回车表示完成；也可输入未做/误操作等备注：')
            with (out/'operator_notes.jsonl').open('a', encoding='utf-8') as f:
                f.write(json.dumps(dict(label=f'{i:02d}_{label}', note=note or '用户确认已完成动作'), ensure_ascii=False)+'\n')
            if not result['complete']:
                print('未取得完整报告，请停止并告知助手；不要拔线。')
                break
        (out/'guided_finished.txt').write_text(datetime.now().isoformat(), encoding='utf-8')
        input('\n采集结束，结果已保存。按回车关闭。')
    else:
        for i in range(args.count):
            result = run_trial(args.port, args.command, f'{args.label}_{i+1}', out)
            if not result['complete']:
                raise SystemExit('Incomplete report; inspect device/USB before continuing.')
            time.sleep(.5)

if __name__ == '__main__':
    main()
