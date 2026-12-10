"""Exercise the flashed lab_debug MCU through its HTTP bridge.

Run after connecting the board: --url http://127.0.0.1:8767 --out PATH
Sounds one five-second alarm at 35% relative volume. Restores sound/mode settings.
GPIO counters verify software output requests, not sound pressure or pin waveforms.
"""
import argparse
import json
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
        req = Request(args.url + path, data=data, headers={'Content-Type': 'application/json'})
        with urlopen(req, timeout=8) as response:
            return json.load(response)

    def command(**body):
        ack = request('/api/command', body)
        assert ack.get('ok'), ack
        return ack

    def state():
        snapshot = request('/api/state?after=999999999')
        assert snapshot['connected'] and not snapshot['stale'], snapshot
        value = snapshot['state']
        if not records or records[-1]['ms'] != value['ms']:
            records.append(value)
        return value

    def wait(predicate, timeout=8):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            value = state()
            if predicate(value):
                return value
            time.sleep(.04)
        raise AssertionError(('timeout', value))

    def double_tap():
        command(cmd='action', value='tap')
        time.sleep(.30)
        command(cmd='action', value='tap')

    def clock_up():
        previous_ms = state()['ms']
        command(cmd='mode', value='sim')
        command(cmd='vector', value=[0, 0, 1])
        return wait(lambda s: s['ms'] > previous_ms and s['state'] == 'Clock' and s['face'] == 5 and
                    s['stable_ms'] >= 500 and all(abs(a-b) < .002 for a,b in zip(s['g'],[0,0,1])))

    def enabled(value):
        current = clock_up()
        if current['alarm_enabled'] != value:
            double_tap()
            wait(lambda s: s['alarm_enabled'] == value and s['sound_notice'])
        assert not state()['sound_storage_error']

    initial = state()
    assert initial['short_timers'] and initial['buzzer_ok'], initial
    try:
        clock_up()
        # One tap wakes without changing mode; a late second tap starts a new pair.
        before = state()['alarm_enabled']
        command(cmd='action', value='tap')
        time.sleep(.8)
        assert state()['alarm_enabled'] == before
        command(cmd='action', value='tap')
        time.sleep(.15)
        assert state()['alarm_enabled'] == before
        time.sleep(.7)
        double_tap()
        wait(lambda s: s['alarm_enabled'] != before and s['sound_notice'])
        (args.out / 'sound_notice.json').write_text(json.dumps(request('/api/state?after=999999999')), encoding='utf-8')
        wait(lambda s: not s['sound_notice'], 2)
        results.append({'clock_double_tap': True, 'single_and_late_taps_ignored': True})

        # Sleep -> first tap wakes and participates in the same double-tap pair.
        clock_up()
        wait(lambda s: not s['display_on'], 65)
        before = state()['alarm_enabled']
        double_tap()
        wait(lambda s: s['alarm_enabled'] != before and s['display_on'] and s['sound_notice'])
        results.append({'wake_pair': True})

        enabled(False)
        command(cmd='sound', volume=35)
        wait(lambda s: s['sound_volume'] == 35)
        # Both settings survive a lifecycle reset; this is not an MCU power cycle.
        saved = clock_up()
        assert not saved['alarm_enabled'] and saved['sound_volume'] == 35

        command(cmd='vector', value=[0, 1, 0])
        wait(lambda s: s['state'] == 'Ready')
        double_tap()
        assert not state()['alarm_enabled']
        wait(lambda s: s['state'] == 'Countdown', 7)
        command(cmd='vector', value=[0, 0, 1])
        wait(lambda s: s['state'] == 'Paused')
        double_tap()
        assert state()['state'] == 'Paused' and not state()['alarm_enabled']
        results.append({'ready_and_pause_do_not_toggle': True, 'session_reset_keeps_sound': True})

        clock_up()
        base = state()['buzzer_pulses']
        command(cmd='vector', value=[0, 1, 0])
        wait(lambda s: s['state'] == 'Alarm', 22)
        wait(lambda s: s['state'] == 'Clock', 7)
        assert state()['buzzer_pulses'] == base and not state()['buzzer_on']
        results.append({'muted_alarm_has_no_pulses': True})

        enabled(True)
        base = state()['buzzer_pulses']
        command(cmd='vector', value=[0, 1, 0])
        wait(lambda s: s['state'] == 'Alarm', 22)
        alarm_mark = len(records) - 1
        end = wait(lambda s: s['state'] == 'Clock', 7)
        assert end['buzzer_pulses'] - base == 10 and not end['buzzer_on'], end
        duties = sorted({s['buzzer_duty'] for s in records[alarm_mark:] if s['buzzer_on']})
        assert all(duty == 12 for duty in duties), duties
        results.append({'audible_alarm_requested_pulses': 10, 'observed_active_duties_at_35_percent': duties})

        # Completed timer-face double-tap still restarts; it must not toggle sound.
        double_tap()
        repeat = wait(lambda s: s['state'] == 'Ready')
        assert repeat['alarm_enabled']
        results.append({'completed_face_double_tap_restarts': True})
        print(json.dumps(results, ensure_ascii=False), flush=True)
    finally:
        try:
            enabled(initial['alarm_enabled'])
            command(cmd='sound', volume=initial['sound_volume'])
            command(cmd='mode', value=initial['mode'])
            if initial['mode'] == 'sim':
                command(cmd='vector', value=initial['g'])
            command(cmd='clock', epoch=int(time.time()))
            results.append({'restored': True})
        finally:
            (args.out / 'results.json').write_text(json.dumps(results, indent=2), encoding='utf-8')
            (args.out / 'states.json').write_text(json.dumps(records, indent=2), encoding='utf-8')
            (args.out / 'initial.json').write_text(json.dumps(initial, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
