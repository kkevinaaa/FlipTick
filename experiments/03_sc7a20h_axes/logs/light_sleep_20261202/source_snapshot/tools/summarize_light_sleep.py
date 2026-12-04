"""Summarize recorded wakeup evidence; missing operator labels stay unconfirmed."""
import argparse
import json
from pathlib import Path


def summarize(folder):
    notes = {}
    protocol = {}
    if (folder / 'protocol_changes.json').exists():
        protocol = json.loads((folder / 'protocol_changes.json').read_text(encoding='utf-8'))
    note_file = folder / 'operator_notes.jsonl'
    if note_file.exists():
        for line in note_file.read_text(encoding='utf-8').splitlines():
            note = json.loads(line)
            notes[note['label']] = note['note']
    results = []
    for path in sorted(folder.glob('*.json')):
        data = json.loads(path.read_text(encoding='utf-8'))
        if 'complete' not in data:
            continue
        lines = data.get('replay', [])
        wakes = []
        xyz_ok = []
        io_errors = None
        for line in lines:
            a = line.split(',')
            if a[0] == 'WAKE':
                wakes.append(dict(trial=int(a[1]), index=int(a[2]), result=int(a[3]),
                                  cause=int(a[4]), sleep_us=int(a[5]), elapsed_us=int(a[6]),
                                  pin_before=int(a[7]), pin_after=int(a[8])))
            elif a[0] in ('BEFORE', 'AFTER', 'FRESH'):
                xyz_ok.append(a[1] == '1')
            elif a[0] == 'END' and len(a) == 3 and a[1].isdigit():
                io_errors = int(a[2])
        label = data['label']
        action = label
        if ('flip' in label and path.name not in protocol.get('already_saved_flip_files', [])
                and protocol.get('action_label_override', {}).get('flip') == 'tilt'):
            action = label.replace('flip', 'tilt')
        base_ok = (data['complete'] and bool(wakes) and io_errors == 0
                   and bool(xyz_ok) and all(xyz_ok)
                   and all(w['result'] == 0 and w['pin_before'] == 0 for w in wakes))
        manual = 'tap' in label or 'flip' in label
        if data['command'] == 'd':
            behavior_ok = (len(wakes) >= 2 and wakes[0]['cause'] == 7
                           and wakes[-1]['cause'] == 4
                           and abs(wakes[-1]['elapsed_us'] - 8000000) < 50000)
        elif manual:
            behavior_ok = bool(wakes) and wakes[0]['cause'] == 7 and wakes[0]['sleep_us'] < 5000000
        else:
            behavior_ok = (len(wakes) == 1 and wakes[0]['cause'] == 4
                           and abs(wakes[0]['sleep_us'] - 5000000) < 50000)
        confirmed = not manual or notes.get(label) == '用户确认已完成动作'
        outcome = ('PASS' if base_ok and behavior_ok and confirmed else
                   'UNCONFIRMED_ACTION' if base_ok and behavior_ok and not confirmed else
                   'INCOMPLETE' if not data['complete'] else 'REVIEW')
        results.append(dict(file=path.name, label=label, action=action, outcome=outcome, wakes=wakes,
                            i2c_errors=io_errors, operator_note=notes.get(label)))
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('folder', type=Path)
    args = ap.parse_args()
    results = summarize(args.folder)
    (args.folder/'summary.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
    for r in results:
        print(r['file'], r['action'], r['outcome'], [(w['cause'], w['sleep_us'], w['elapsed_us']) for w in r['wakes']])


if __name__ == '__main__':
    main()
