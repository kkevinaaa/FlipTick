"""Verify clock tilt on the actual lab_debug MCU via its HTTP bridge.

No desktop lifecycle simulator. Restores the original mode/vector and time.
Run: --url http://127.0.0.1:8768 --out PATH
"""
import argparse
import json
import math
from pathlib import Path
import time
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--url', required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    records, results = [], []

    def request(path, body=None):
        data = None if body is None else json.dumps(body).encode()
        with urlopen(Request(args.url + path, data=data,
                             headers={'Content-Type': 'application/json'}), timeout=8) as response:
            return json.load(response)

    def command(**body):
        ack = request('/api/command', body)
        assert ack.get('ok'), ack

    def state():
        reply = request('/api/state?after=999999999')
        assert reply['connected'] and not reply['stale'], reply
        value = reply['state']
        if not records or records[-1]['ms'] != value['ms']:
            records.append(value)
        return value

    def wait(predicate, timeout=5):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            value = state()
            if predicate(value):
                return value
            time.sleep(.05)
        raise AssertionError(('timeout', value))

    def hold(seconds, predicate):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            value = state()
            assert predicate(value), value
            time.sleep(.05)

    def vector(value):
        command(cmd='vector', value=value)

    def tilt(angle, x, y):
        # Synthetic sensor +Z is the screen-up binding in Lab simulation.
        a = math.radians(angle)
        norm = math.hypot(x, y)
        vector([x / norm * math.sin(a), y / norm * math.sin(a), math.cos(a)])

    def flat(reset=False):
        previous_ms = state()['ms']
        if reset:
            command(cmd='mode', value='sim')
        vector([0, 0, 1])
        return wait(lambda s: s['ms'] > previous_ms and s['state'] == 'Clock' and s['face'] == 5 and
                    s['clock_tilt_armed'] and s['stable_ms'] >= 500 and
                    all(abs(a-b) < .002 for a,b in zip(s['g'], [0,0,1])))

    def changed(rotation):
        return wait(lambda s: s['state'] == 'Clock' and s['rotation'] == rotation and
                    not s['clock_tilt_armed'] and 30 <= s['clock_tilt_deg'] < 60)

    initial = state()
    assert initial['short_timers'] and 'clock_tilt_armed' in initial, initial
    try:
        for index, (x, y, rotation) in enumerate([(1, 0, 1), (0, -1, 2), (-1, 0, 3), (0, 1, 0)]):
            start = flat(reset=True)
            tilt(35, x, y)
            selected = changed(rotation)
            assert selected['remaining_ms'] == 0 and selected['ready_ms'] == 0
            assert selected['i2c_errors'] == start['i2c_errors']
            frame = request('/api/state?after=999999999')
            (args.out / f'direction_{index}.json').write_text(json.dumps(frame), encoding='utf-8')
            hold(.5, lambda s: s['state'] == 'Clock' and s['rotation'] == rotation)
            flat()
            assert state()['rotation'] == rotation
            results.append({'direction': rotation, 'clock_only_and_flat_retention': True})

        # Hold a non-default rotation while testing the trigger and corner gap.
        flat(reset=True)
        tilt(35, 1, 0)
        changed(1)
        # Moving to another inclined direction without a flat hold must not rearm.
        tilt(35, 0, 1)
        hold(1.2, lambda s: s['state'] == 'Clock' and s['rotation'] == 1)
        flat()
        tilt(29, 0, 1)
        hold(1.2, lambda s: s['state'] == 'Clock' and s['rotation'] == 1)
        flat()
        tilt(35, 1, 1)
        hold(1.2, lambda s: s['state'] == 'Clock' and s['rotation'] == 1)
        flat()
        # A brief crossing must be rejected; do not wait only for a final state.
        mark = len(records)
        tilt(35, 0, 1)
        time.sleep(.1)
        vector([0, 0, 1])
        hold(1.2, lambda s: s['state'] == 'Clock' and s['rotation'] == 1)
        assert all(s['rotation'] == 1 and s['state'] == 'Clock' for s in records[mark:])
        results.append({'one_change_per_tilt': True, 'below_threshold_ignored': True,
                        'diagonal_ignored': True, 'brief_crossing_ignored': True})

        # A genuine side placement must still select a timer, not stay in Clock.
        flat(reset=True)
        vector([0, 1, 0])
        ready = wait(lambda s: s['state'] == 'Ready')
        assert ready['face'] == 1 and ready['rotation'] == 0
        wait(lambda s: s['state'] == 'Countdown', 7)
        tilt(35, 1, 0)
        hold(1.2, lambda s: s['state'] == 'Countdown' and s['rotation'] == 0)
        vector([0, 0, 1])
        wait(lambda s: s['state'] == 'Paused')
        tilt(35, -1, 0)
        hold(1.2, lambda s: s['state'] == 'Paused' and s['rotation'] == 0)
        results.append({'side_starts_ready': True, 'countdown_and_pause_ignore_clock_tilt': True})

        # Facing down cannot arm the screen-up clock shortcut.
        command(cmd='mode', value='sim')
        vector([0, 0, -1])
        wait(lambda s: s['state'] == 'Clock' and s['face'] == 6)
        before = state()['rotation']
        tilt(130, 1, 0)
        hold(1.2, lambda s: s['state'] == 'Clock' and s['rotation'] == before and not s['clock_tilt_armed'])
        results.append({'screen_down_does_not_arm': True})
        print(json.dumps(results), flush=True)
    finally:
        try:
            command(cmd='mode', value=initial['mode'])
            if initial['mode'] == 'sim':
                vector(initial['g'])
            command(cmd='clock', epoch=int(time.time()))
            results.append({'restored': True})
        finally:
            (args.out / 'initial.json').write_text(json.dumps(initial, indent=2), encoding='utf-8')
            (args.out / 'states.json').write_text(json.dumps(records, indent=2), encoding='utf-8')
            (args.out / 'results.json').write_text(json.dumps(results, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
