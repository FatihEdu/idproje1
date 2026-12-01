#!/usr/bin/env python3
"""Grand Neo GT-I9060 API17 GPS v10 isolated acceptance (Python 3.8+).
No installation, removal, disable-user, force-stop, reboot, or settings writes.
Only sends start/stop to GPS v10. Run with GPS enabled in Android settings.
"""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid
import zipfile

GPS = 'com.fmweather.grandneo.gpstime.v10'
FM = 'com.fmweather.grandneo.bridge07'
PREFIX = 'com.fmweather.grandneo.'
COMP = GPS + '/.GpsTimeService'
MARKER = 'FMGPS_JSON:'
WAKE_TAG = 'FMWeather:GpsTimeBridge'

class Blocked(Exception): pass
class LinkFailure(Blocked): pass
class Restart(LinkFailure): pass

def utc_now():
    return dt.datetime.now(dt.timezone.utc).isoformat()

def append_json(path, value):
    with path.open('a', encoding='utf-8') as f:
        f.write(json.dumps(value, ensure_ascii=False) + '\n')
        f.flush()
        os.fsync(f.fileno())

def identity_parts(boot, ps, read_stat):
    boot = boot.strip()
    if not re.fullmatch(r'[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}', boot):
        raise LinkFailure('Invalid boot ID: ' + boot[:120])
    pids = [line.split()[1] for line in ps.splitlines() if len(line.split()) >= 3
            and line.split()[-1] == 'system_server' and line.split()[1].isdigit()]
    if len(pids) != 1:
        raise LinkFailure('Cannot identify system_server uniquely')
    pid = pids[0]
    stat = read_stat(pid).strip()
    fields = stat.rsplit(')', 1)[-1].split()
    if not stat.startswith(pid + ' (') or len(fields) < 20 or not fields[19].isdigit():
        raise LinkFailure('Invalid system_server stat')
    return {'boot_id': boot.lower(), 'system_server_pid': int(pid), 'system_server_start_ticks': int(fields[19])}

def classify_identity(expected, actual):
    if expected['boot_id'] != actual['boot_id']:
        return 'KERNEL_RESTART'
    if expected != actual:
        return 'FRAMEWORK_RESTART'
    return 'UNCHANGED'

def project_services(out):
    if 'ACTIVITY MANAGER SERVICES' not in out:
        raise LinkFailure('Unrecognized activity services dump')
    # Include all project service records, not merely the requested component.
    return [line.strip() for line in out.splitlines() if 'ServiceRecord{' in line and PREFIX in line]

def parse_snapshot(out):
    rows = [line.split(MARKER, 1)[1].strip() for line in out.splitlines() if MARKER in line]
    if not rows:
        return None
    if len(rows) != 1:
        raise Blocked('Ambiguous FMGPS_JSON snapshots')
    try:
        snap = json.loads(rows[0])
    except ValueError as e:
        raise Blocked('Invalid GPS JSON: ' + str(e)) from e
    if not isinstance(snap, dict) or snap.get('version') != 'v10' or snap.get('bridge_version') != '0.10.0':
        raise Blocked('GPS snapshot version mismatch or snapshot error')
    return snap

def fresh_fix(s):
    age = s.get('time_monotonic_fix_age_ms')
    if not (s.get('gps_fix_received') is True and s.get('time_source') == 'GPS_MONOTONIC'
            and s.get('time_estimate_usable') is True and s.get('time_reference_is_fresh_gps') is True
            and type(age) is int and 0 <= age <= 60000):
        return False
    try:
        dt.datetime.strptime(s['time_estimated_utc'], '%Y-%m-%dT%H:%M:%S.%fZ')
    except (ValueError, TypeError, KeyError):
        return False
    return True

def check_time_policy(s, host_now):
    """Compare only on the test PC. Never feed host wall time to the bridge."""
    if s.get('time_wall_clock_used_for_estimate') is not False:
        raise Blocked('Wall-clock independence not reported')
    if s.get('time_is_authoritative_utc') is not False or s.get('time_accuracy_bound_ms') is not None or s.get('time_last_verified_sync_age_ms') is not None:
        raise Blocked('Unsupported synchronization/accuracy claim')
    quality = s.get('time_quality')
    if quality == 'UNAVAILABLE':
        if s.get('time_estimated_utc') is not None or s.get('time_estimate_usable') is not False:
            raise Blocked('Unavailable time exposed as usable')
        return None
    if quality not in ('GNSS_FIX_TIME','NMEA_TIME_UNVERIFIED','HOLDOVER') or s.get('time_estimate_usable') is not True:
        raise Blocked('Invalid clock quality')
    try:
        def parse(key): return dt.datetime.strptime(s[key], '%Y-%m-%dT%H:%M:%S.%fZ').replace(tzinfo=dt.timezone.utc)
        est, raw, anchor = parse('time_estimated_utc'), parse('time_anchor_raw_utc'), parse('time_anchor_gps_utc')
        weeks, age = s['time_rollover_weeks'], s['time_anchor_age_ms']
        if type(weeks) is not int or weeks not in (0,1024) or (anchor-raw)!=dt.timedelta(weeks=weeks):
            raise Blocked('Rollover metadata mismatch')
        if not dt.datetime(2026,1,1,tzinfo=dt.timezone.utc) <= anchor < dt.datetime(2045,1,1,tzinfo=dt.timezone.utc):
            raise Blocked('Anchor outside commissioning era')
        if type(age) is not int or not 0 <= age <= 3600000 or est-anchor != dt.timedelta(milliseconds=age):
            raise Blocked('Monotonic estimate mismatch')
        if quality=='NMEA_TIME_UNVERIFIED' and (s.get('time_source')!='NMEA_MONOTONIC' or s.get('time_anchor_origin') not in ('RMC_A','RMC_V','ZDA') or age>10000):
            raise Blocked('Invalid NMEA time metadata')
        return round((est-host_now).total_seconds()*1000)
    except (KeyError,TypeError,ValueError) as e:
        raise Blocked('Malformed time metadata: '+str(e)) from e

def start_reply(s, req):
    return next((r for r in s.get('responses', []) if isinstance(r, dict)
                 and r.get('request_id') == req and r.get('sequence') == 1 and r.get('action') == 'start'), None)

def wake_count(out):
    m = re.search(r'(?m)^\s*Wake Locks: size=(\d+)\s*$', out)
    if not m:
        raise Blocked('Cannot verify current wake-lock list (unexpected power dump)')
    # Match the actual wake-lock tag in the Wake Locks section, not history.
    n = int(m.group(1))
    lines = out[m.end():].splitlines()
    entries = []
    for line in lines:
        if not line.strip():
            continue
        if re.match(r'^\s*(?:PARTIAL_WAKE_LOCK|FULL_WAKE_LOCK|SCREEN_DIM_WAKE_LOCK|SCREEN_BRIGHT_WAKE_LOCK|PROXIMITY_SCREEN_OFF_WAKE_LOCK|DOZE_WAKE_LOCK|DRAW_WAKE_LOCK|UNKNOWN)', line):
            entries.append(line)
        else:
            break
    if len(entries) != n:
        raise Blocked('Cannot parse all current wake locks (%d/%d)' % (len(entries), n))
    return sum(WAKE_TAG in line for line in entries)

class ADB:
    def __init__(self, executable, folder, timeout):
        self.executable, self.folder, self.timeout = executable, folder, timeout
        self.serial = None
        self.failed = False
        self.baseline = None
        self.last_identity = None
        self.restart = None

    def run(self, *args):
        if self.failed:
            raise LinkFailure('ADB circuit open: no further commands sent')
        cmd = [self.executable] + (['-s', self.serial] if self.serial else []) + list(args)
        record = {'utc': utc_now(), 'argv': cmd}
        t = time.monotonic()
        try:
            p = subprocess.run(cmd, capture_output=True, timeout=self.timeout)
            out = p.stdout.decode('utf-8', 'replace')
            err = p.stderr.decode('utf-8', 'replace')
            record.update(stdout=out, stderr=err, returncode=p.returncode)
            if p.returncode != 0 or re.search(r'(?im)^\s*(?:error:|error\s+type\s+\d+|failure\b|killed\s*$|exception\b|securityexception|java\.lang\.|/system/bin/sh:|can.t find service:|can.t access service:|unable to find service:)', out + '\n' + err):
                raise LinkFailure('ADB/shell rejected: ' + (err.strip() or out.strip())[:350])
            return out
        except (OSError, subprocess.TimeoutExpired, LinkFailure) as e:
            self.failed = True
            record['error'] = str(e)
            if isinstance(e, subprocess.TimeoutExpired):
                record['partial_stdout'] = (e.stdout or b'').decode('utf-8', 'replace')
                record['partial_stderr'] = (e.stderr or b'').decode('utf-8', 'replace')
            raise LinkFailure(str(e)) from e
        finally:
            record['duration_s'] = round(time.monotonic() - t, 3)
            append_json(self.folder / 'commands.jsonl', record)

    def shell(self, *args):
        return self.run('shell', *args)

    def identity(self):
        try:
            x = identity_parts(self.shell('cat', '/proc/sys/kernel/random/boot_id'), self.shell('ps'),
                               lambda pid: self.shell('cat', '/proc/' + pid + '/stat'))
        except LinkFailure:
            self.failed = True
            raise
        self.last_identity = x
        append_json(self.folder / 'identity.jsonl', {'utc': utc_now(), **x})
        if self.baseline is None:
            self.baseline = x
        else:
            changed = classify_identity(self.baseline, x)
            if changed != 'UNCHANGED':
                self.restart = changed
                self.failed = True
                raise Restart(changed + ': ' + json.dumps(x))
        return x

    def checked(self, *args):
        self.identity()
        out = self.shell(*args)
        self.identity()
        return out

    def services(self):
        try:
            return project_services(self.checked('dumpsys', 'activity', 'services'))
        except LinkFailure:
            self.failed = True
            raise

    def action(self, action, req, sequence):
        return self.checked('am', 'startservice', '--user', '0', '-n', COMP,
                            '--es', 'action', action, '--es', 'request_id', req, '--ei', 'sequence', str(sequence))

    def snapshot(self):
        return parse_snapshot(self.checked('dumpsys', 'activity', 'service', COMP))


def acceptance(a, adb, folder, report):
    online = [m.group(1) for l in adb.run('devices').splitlines() if (m := re.fullmatch(r'(\S+)\s+device\s*', l))]
    if a.serial:
        if a.serial not in online:
            raise Blocked('Selected device is not online')
        adb.serial = a.serial
    elif len(online) == 1:
        adb.serial = online[0]
    else:
        raise Blocked('Exactly one online device required; use --serial if needed')
    report['serial'] = adb.serial
    report['model'] = adb.shell('getprop', 'ro.product.model').strip()
    report['sdk'] = adb.shell('getprop', 'ro.build.version.sdk').strip()
    if (report['model'], report['sdk']) != ('GT-I9060', '17'):
        raise Blocked('Expected GT-I9060 / API17')
    adb.identity()
    report['initial_identity'] = adb.baseline
    packages = adb.checked('pm', 'list', 'packages')
    rows = [l.strip() for l in packages.splitlines() if l.strip()]
    if not rows or any(not re.fullmatch(r'package:[\w.]+', l) for l in rows):
        raise LinkFailure('Unrecognized package list')
    project = sorted(l[8:] for l in rows if l.startswith('package:' + PREFIX))
    report['project_packages'] = project
    if set(project) != {GPS, FM}:
        raise Blocked('Expected only GPS v10 and FM r8; no package changes made: ' + repr(project))
    for pkg, code, version in ((GPS,11,'0.10.0'), (FM,15,'0.7.8')):
        dump = adb.checked('dumpsys', 'package', pkg)
        if not re.search(r'\bversionCode=' + str(code) + r'\b', dump) or not re.search(r'\bversionName=' + re.escape(version) + r'\s*$', dump, re.M):
            raise Blocked('Installed version not verified: ' + pkg)
    report['versions_verified'] = True
    battery = adb.checked('dumpsys', 'battery')
    (folder / 'battery_before.txt').write_text(battery, encoding='utf-8')
    report['battery_before'] = {k:v for k,v in re.findall(r'^\s*(level|voltage|temperature|USB powered|AC powered):\s*(.+)$', battery, re.M)}
    busy = adb.services()
    if busy:
        raise Blocked('Existing project services active; close manually: ' + repr(busy))
    if wake_count(adb.checked('dumpsys', 'power')):
        raise Blocked('GPS bridge wake lock already present')
    providers = adb.checked('settings', 'get', 'secure', 'location_providers_allowed').strip()
    report['location_providers_allowed'] = providers
    if 'gps' not in [s.strip() for s in providers.split(',')]:
        raise Blocked('Enable GPS manually in Android settings; script will not change settings')
    print('Preflight OK. Starting only GPS v10.', flush=True)
    req = 'clean_accept_' + uuid.uuid4().hex
    report['start_requested'] = True
    adb.action('start', req, 1)
    end = time.monotonic() + 20
    snap = None
    while time.monotonic() < end:
        s = adb.snapshot()
        if s is not None:
            append_json(folder / 'snapshots.jsonl', {'host_utc': utc_now(), 'phase':'start', 'snapshot':s})
            ack = start_reply(s, req)
            if ack is not None:
                if ack.get('ok') is not True or s.get('running') is not True:
                    raise Blocked('GPS start rejected: ' + repr(ack))
                snap = s
                break
        time.sleep(1)
    if snap is None:
        raise Blocked('Start acknowledgement not observed')
    report['start_ack_verified'] = True
    session = snap.get('session_id')
    if not isinstance(session,str) or not session:
        raise Blocked('Missing GPS session identity')
    report['session_id'] = session
    seen = set()
    last_elapsed = -1
    last_acquired = -1
    last_nmea = -1
    matched_anchors = set()
    mismatched_fresh = 0
    finish = time.monotonic() + a.seconds
    while True:
        append_json(folder / 'snapshots.jsonl', {'host_utc':utc_now(),'phase':'sampling','snapshot':snap})
        if snap.get('session_id') != session or snap.get('running') is not True:
            raise Blocked('GPS service restarted or stopped')
        for k in ('gps_provider_enabled','gps_status_listener_registered','nmea_listener_registered','wake_lock_held'):
            if snap.get(k) is not True:
                raise Blocked('GPS snapshot failed: ' + k)
        if snap.get('wake_lock_timeout_ms') != 90000 or snap.get('wake_lock_renew_interval_ms') != 30000:
            raise Blocked('Unexpected wake-lock policy')
        elapsed = snap.get('elapsed_realtime_ms'); acquired = snap.get('wake_lock_last_acquired_ms'); nmea = snap.get('nmea_raw_total')
        if (type(elapsed) is not int or type(acquired) is not int or type(nmea) is not int
                or elapsed < last_elapsed or acquired < last_acquired or nmea < last_nmea
                or acquired < 0 or acquired > elapsed or elapsed-acquired >= 90000 or nmea < 0):
            raise Blocked('Invalid or regressing elapsed / wake lock / NMEA counters')
        seen.add(acquired)
        last_elapsed, last_acquired, last_nmea = elapsed, acquired, nmea
        report['wake_lock_renewal_count_observed'] = len(seen)-1
        report['wake_lock_renewal_observed'] = len(seen)>1
        report['fresh_gps_observed'] |= fresh_fix(snap)
        report['nmea_raw_total'] = nmea
        report['nmea_observed'] |= nmea>0
        report['satellites_visible'] = snap.get('satellites_visible')
        report['time_quality'] = snap.get('time_quality')
        report['last_estimated_utc'] = snap.get('time_estimated_utc')
        report['sample_count'] += 1
        delta=check_time_policy(snap, dt.datetime.now(dt.timezone.utc))
        if delta is not None:
            report['time_estimate_samples'] += 1
            report['max_abs_time_minus_host_approx_ms'] = max(report.get('max_abs_time_minus_host_approx_ms',0),abs(delta))
            report['last_time_minus_host_approx_ms'] = delta
            report['rollover_weeks'] = snap['time_rollover_weeks']
            report['last_time_origin'] = snap['time_anchor_origin']
            if snap['time_quality'] in ('GNSS_FIX_TIME','NMEA_TIME_UNVERIFIED'):
                if abs(delta)<=5000:
                    matched_anchors.add(snap['time_anchor_elapsed_ms'])
                else:
                    mismatched_fresh += 1
            report['matching_distinct_time_anchors'] = len(matched_anchors)
            report['fresh_time_host_mismatch_samples'] = mismatched_fresh
        if fresh_fix(snap):
            report['last_fresh_gps_utc'] = snap['time_estimated_utc']
            gps_utc=dt.datetime.strptime(snap['time_estimated_utc'],'%Y-%m-%dT%H:%M:%S.%fZ').replace(tzinfo=dt.timezone.utc)
            report['gps_minus_host_wall_approx_ms'] = round((gps_utc-dt.datetime.now(dt.timezone.utc)).total_seconds()*1000)
        if str(snap.get('last_error') or '').startswith('WAKE_LOCK_ERROR'):
            raise Blocked('GPS reported wake-lock error')
        print('GPS sats=%s NMEA=%s UTC=%s fresh=%s renewals=%s' % (report['satellites_visible'], nmea, report['last_estimated_utc'], report['fresh_gps_observed'], len(seen)-1), flush=True)
        if time.monotonic() >= finish:
            break
        time.sleep(min(a.poll, max(0, finish-time.monotonic())))
        snap = adb.snapshot()
        if snap is None:
            raise Blocked('GPS snapshot disappeared')
    if not report['wake_lock_renewal_observed']:
        raise Blocked('Wake-lock renewal not observed')
    report['sampling_passed'] = True
    report['time_matches_host'] = len(matched_anchors)>=3 and mismatched_fresh==0


def stop_and_verify(adb, report):
    # A disappeared service is not restarted merely to send a stop command.
    current = adb.services()
    if any(GPS in line for line in current):
        adb.action('stop', 'clean_stop_'+uuid.uuid4().hex, 2)
    end = time.monotonic()+15
    while True:
        if not any(GPS in line for line in adb.services()):
            report['service_absent_after_stop'] = True
            break
        if time.monotonic() >= end:
            raise Blocked('GPS service did not disappear after stop')
        time.sleep(1)
    report['wake_lock_released'] = wake_count(adb.checked('dumpsys','power')) == 0
    if not report['wake_lock_released']:
        raise Blocked('GPS wake lock still present after service stop')
    report['stop_confirmed'] = True
    print('GPS stopped; service and wake lock absent.', flush=True)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--adb',default='adb'); p.add_argument('--serial')
    p.add_argument('--seconds',type=int,default=120); p.add_argument('--poll',type=float,default=5)
    p.add_argument('--timeout',type=float,default=20); p.add_argument('--output',type=Path,default=Path.cwd())
    a = p.parse_args(argv)
    if a.seconds < 100 or not 1 <= a.poll <= 10 or not 5 <= a.timeout <= 60:
        p.error('seconds >= 100; poll 1..10; timeout 5..60')
    folder = a.output / ('GrandNeo_GPS_v10_Clean_Acceptance_' + dt.datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:6])
    folder.mkdir(parents=True)
    report = {'revision':'v10-final-1','result':'INCOMPLETE','start_requested':False,'start_ack_verified':False,
              'sampling_passed':False,'fresh_gps_observed':False,'nmea_observed':False,'sample_count':0,'time_estimate_samples':0,'time_matches_host':False,
              'wake_lock_renewal_observed':False,'stop_confirmed':False,'utc_independently_verified':False,
              'boot_autostart_tested':False,'screen_off_independently_verified':False}
    adb = ADB(a.adb, folder, a.timeout)
    try:
        acceptance(a, adb, folder, report)
    except KeyboardInterrupt:
        # ADB subprocess may have been interrupted; do not issue another mutation.
        adb.failed = True
        report['error'] = 'Interrupted by user; no further ADB commands'
        report['result'] = 'INTERRUPTED'
    except Exception as e:
        report['error'] = str(e)
        if isinstance(e, LinkFailure):
            adb.failed = True
        report['result'] = 'FAILED_OR_BLOCKED'
    finally:
        if report['start_requested'] and not adb.failed:
            try:
                stop_and_verify(adb, report)
                (folder / 'battery_after.txt').write_text(adb.checked('dumpsys','battery'),encoding='utf-8')
            except KeyboardInterrupt:
                adb.failed=True
                report['cleanup_error']='Interrupted during cleanup'
            except Exception as e:
                if isinstance(e, LinkFailure): adb.failed=True
                report['cleanup_error']=str(e)
        report['last_observed_identity'] = adb.last_identity
        report['restart_detected'] = adb.restart
        report['identity_monitoring'] = ('RESTART_DETECTED' if adb.restart else 'UNKNOWN_AFTER_FAILURE' if adb.failed else 'UNCHANGED_IN_OBSERVED_SAMPLES' if adb.baseline else 'NOT_ESTABLISHED')
        if report['start_requested'] and not report['stop_confirmed']:
            report['cleanup_warning'] = 'Stop not verified. After device is stable, use v10 notification Durdur or Android app settings. Do not rerun automatically.'
        if adb.restart:
            report['result'] = adb.restart
        elif adb.failed and report['result'] != 'INTERRUPTED':
            report['result'] = 'ADB_OR_IDENTITY_FAILURE'
        elif report['sampling_passed'] and report['stop_confirmed'] and 'cleanup_error' not in report and 'error' not in report:
            report['result'] = ('SERVICE_PASS_TIME_MATCHES_HOST' if report['time_matches_host'] else 'SERVICE_PASS_TIME_PENDING_OR_MISMATCH')
        elif report['result'] == 'INCOMPLETE':
            report['result'] = 'FAILED_OR_BLOCKED'
        (folder / 'summary.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
        archive = folder.with_suffix('.zip')
        with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
            for f in sorted(folder.iterdir()):
                if f.is_file(): z.write(f, f.name)
        print(json.dumps(report,indent=2,ensure_ascii=False), '\nLogs:',folder.resolve(),'\nZIP:',archive.resolve(),flush=True)
    return 0 if report['result'].startswith('SERVICE_PASS') else 1

if __name__=='__main__':
    sys.exit(main())
