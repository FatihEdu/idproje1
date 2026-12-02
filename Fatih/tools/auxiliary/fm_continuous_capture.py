#!/usr/bin/env python3
"""FM Weather FMP1 continuous Opus collector and candidate detector.

Place fm_capture.local.txt beside this file (one ADB serial on first line).
Keep that file and all capture outputs out of Git. Python 3.9+.
Default: start FM Bridge via ADB if absent, turn on FM and tune if needed.
One live session, retain all audio in Ogg Opus segments.
Detect 5 short + 1 long ~1 kHz time signals on live PCM across all hours.
Archive all audio once, without duplicate candidate clips by default. Ctrl+C finalizes files.
Timing is estimated from host arrival and frame indices, not RF timestamps.
Speech activity + schedule is NOT a verified bulletin classifier.
RF telemetry is sampled independently; low/unknown SNR excludes analysis, not archive.
Recover disconnected old streams and bounded transport failures by verified stop/start.
Default output: captures/ beside this script, never Downloads.
Requires FFmpeg/FFprobe with libopus; optional legacy VAD needs webrtcvad-wheels.
"""
import argparse
import builtins
import math
import datetime as dt
import json
import os
from pathlib import Path
import re
import shutil
import socket
import struct
import subprocess
import sys
import time
import uuid
import queue
import threading

RATE, CHANNELS, WIDTH = 44100, 2, 2
FRAME_BYTES = CHANNELS * WIDTH
NS = 1_000_000_000
HEADER = struct.Struct('!qI')
COMPONENT = 'com.fmweather.grandneo.bridge07/.FmService'
LOCAL_CONFIG = 'fm_capture.local.txt'
VERSION = '6.0'
from tone_detector import TimeSignalDetector



class LiveConsole:
    """Keep the latest RF line at the bottom, without terminal escape sequences."""
    def __init__(self):
        self.lock = threading.RLock()
        self.line = ''
        self.width = 0

    def _erase(self):
        if self.width:
            sys.stdout.write('\r' + ' '*self.width + '\r')
            self.width = 0

    def _draw(self):
        if self.line and sys.stdout.isatty():
            width = max(10, shutil.get_terminal_size((100, 24)).columns-1)
            line = self.line[:width]
            sys.stdout.write('\r'+line)
            self.width = len(line)
            sys.stdout.flush()

    def update(self, line):
        with self.lock:
            self._erase()
            self.line = line
            if sys.stdout.isatty(): self._draw()
            else: builtins.print(line, flush=True)

    def message(self, *args, **kwargs):
        with self.lock:
            self._erase()
            builtins.print(*args, **kwargs)
            self._draw()

    def finish(self):
        with self.lock:
            if self.width: sys.stdout.write('\n'); sys.stdout.flush()
            self.line = ''; self.width = 0

CONSOLE = LiveConsole()
print = CONSOLE.message


def default_output():
    return Path(__file__).resolve().parent/'captures'


def rf_measurement(s, session, frequency, max_age_ms=3000):
    """Only fresh, same-session, expected-station observations qualify."""
    f=s.get('fm') or {}; d=s.get('digital_audio') or {}; age=s.get('status_age_ms')
    if s.get('status_error') is not None or type(age) not in (int,float) or not 0<=age<=max_age_ms:
        raise ValueError('RF status stale or unavailable')
    if d.get('session_id')!=session or d.get('state')!='RUNNING' or d.get('mode')!='stream' or d.get('cleanup_unconfirmed') is not False:
        raise ValueError('RF status belongs to a different or inactive stream')
    if f.get('on') is not True or f.get('frequency_khz')!=frequency:
        raise ValueError('FM off or unexpected frequency')
    snr=f.get('snr_raw'); rssi=f.get('rssi_raw')
    if type(snr) not in (int,float) or not math.isfinite(snr):
        raise ValueError('SNR unavailable')
    if type(rssi) not in (int,float) or not math.isfinite(rssi): rssi=None
    return {'snr_raw':snr,'rssi_raw':rssi,'status_age_ms':age,'frequency_khz':frequency,
            'rds_state':f.get('rds_reception_state')}


def rf_coverage(samples, start, end, threshold, ttl):
    """Forward-hold samples at most ttl seconds; unknown never qualifies."""
    good=[]; known=0.; low=0.; values=[]; rssis=[]
    ordered=sorted(samples,key=lambda x:x['epoch_s'])
    for i,row in enumerate(ordered):
        t=row['epoch_s']; nxt=ordered[i+1]['epoch_s'] if i+1<len(ordered) else end
        lo=max(start,t); hi=min(end,t+ttl,nxt)
        if hi<=lo or row.get('snr_raw') is None: continue
        snr=row['snr_raw']; known+=hi-lo; values.append(snr)
        if row.get('rssi_raw') is not None: rssis.append(row['rssi_raw'])
        if snr>=threshold:
            if good and lo<=good[-1][1]+1e-6: good[-1][1]=hi
            else: good.append([lo,hi])
        else: low+=hi-lo
    good_seconds=sum(b-a for a,b in good)
    return {'snr_threshold_raw':threshold,'sample_ttl_seconds':ttl,'known_seconds':known,
            'good_seconds':good_seconds,'low_seconds':low,'unknown_seconds':max(0.,end-start-known),
            'snr_min_raw':min(values) if values else None,'snr_max_raw':max(values) if values else None,
            'rssi_min_raw':min(rssis) if rssis else None,'rssi_max_raw':max(rssis) if rssis else None,
            'good_intervals_seconds':[[a-start,b-start] for a,b in good]}


class RFMonitor:
    def __init__(self, adb, directory, session, frequency, threshold, interval):
        self.adb,self.dir,self.session,self.frequency=adb,directory,session,frequency
        self.threshold,self.interval=threshold,interval
        self.ttl=max(5.,interval*2.5)
        self.samples=[]; self.lock=threading.Lock(); self.stop=threading.Event(); self.error=None
        self.thread=threading.Thread(target=self.run,name='rf-monitor',daemon=True)

    def start(self): self.thread.start()

    def summary(self, info):
        start=dt.datetime.fromisoformat(info['estimated_start']).timestamp()
        end=dt.datetime.fromisoformat(info['estimated_end_exclusive']).timestamp()
        with self.lock: rows=list(self.samples)
        return rf_coverage(rows,start,end,self.threshold,self.ttl)

    def run(self):
        try:
            with (self.dir/'rf_metrics.jsonl').open('x',encoding='utf-8',buffering=1) as file:
                while not self.stop.is_set():
                    started=time.monotonic(); wall=time.time(); row={}
                    try:
                        s=self.adb.command('status')
                        row=rf_measurement(s,self.session,self.frequency)
                        wall=time.time()-row['status_age_ms']/1000
                        quality='OK' if row['snr_raw']>=self.threshold else 'LOW - tone scan continues'
                        line=f"SNR: {row['snr_raw']} | RSSI: {row['rssi_raw']} | {quality} | min: {self.threshold} | {dt.datetime.now():%H:%M:%S}"
                    except Exception as exc:
                        wall=time.time(); row={'snr_raw':None,'rssi_raw':None,'error_type':type(exc).__name__}
                        line=f'SNR: UNKNOWN | RSSI: UNKNOWN | tone scan continues | {dt.datetime.now():%H:%M:%S}'
                    row.update(epoch_s=wall,observed_at=stamp(int(wall*NS)),session_id=self.session)
                    with self.lock:
                        self.samples.append(row)
                        # Each segment is at most one hour; retain 2 hours of measurements.
                        cutoff=wall-7200
                        if len(self.samples)>10000 or self.samples[0]['epoch_s']<cutoff:
                            self.samples=[r for r in self.samples if r['epoch_s']>=cutoff]
                    file.write(json.dumps(row,ensure_ascii=False)+'\n'); file.flush()
                    CONSOLE.update(line)
                    self.stop.wait(max(0.,self.interval-(time.monotonic()-started)))
        except Exception as exc:
            self.error=type(exc).__name__
            CONSOLE.update('SNR: UNKNOWN | RF telemetry failed | tone scan continues')

    def finish(self):
        self.stop.set()
        self.thread.join()
        CONSOLE.finish()


def stamp(ns):
    return dt.datetime.fromtimestamp(ns / NS, dt.timezone.utc).astimezone().isoformat(timespec='milliseconds')


def ceildiv(a, b):
    return -(-a // b)


def window_for(ns, pre, post, margin=0):
    """Return (type, nominal hour epoch ns, start ns, end ns).
    Shift the hour by pre minutes so that HH-5 is in the next target hour.
    Uses the host local offset at the shifted instant; Turkish time has no DST.
    """
    shifted = ns + (pre * 60 + margin) * NS
    d = dt.datetime.fromtimestamp(shifted // NS)
    h = (shifted // NS - d.minute * 60 - d.second) * NS
    start = h - (pre * 60 + margin) * NS
    end = h + (post * 60 + margin) * NS
    if ns < end:
        return 'candidate', h, start, end
    return 'between', h, end, h + ((60-pre) * 60 - margin) * NS


def exact(sock, size):
    result = bytearray()
    while len(result) < size:
        data = sock.recv(size-len(result))
        if not data:
            raise EOFError('FMP1 connection closed')
        result.extend(data)
    return bytes(result)


def handshake(sock, session, token):
    if not re.fullmatch(r'[0-9a-f]{32}', token):
        raise ValueError('Invalid FMP1 token format')
    if not re.fullmatch(r'[0-9a-fA-F-]{36}', session):
        raise ValueError('Invalid FMP1 session ID')
    sock.sendall((token+'\n').encode('ascii'))
    expected = ('FMP1 '+session+'\n').encode('ascii')
    if exact(sock, len(expected)) != expected:
        raise ValueError('FMP1 handshake mismatch')


def read_packet(sock):
    first, size = HEADER.unpack(exact(sock, HEADER.size))
    if first < 0 or size < FRAME_BYTES or size > 8192 or size % FRAME_BYTES:
        raise ValueError('Invalid FMP1 block header')
    return first, exact(sock, size)


class SnapshotAbsent(RuntimeError):
    """No running FM service was reported by dumpsys."""


class AdbTransportError(RuntimeError):
    """ADB transport or subprocess failure, not a malformed snapshot."""


class StreamTransportError(RuntimeError):
    """Only socket I/O failures qualify for automatic session recovery."""


class Adb:
    def __init__(self, exe, serial):
        self.exe, self.serial, self.seq = exe, serial, 0
        self.secrets = [serial]

    def redact(self, value):
        s = str(value)
        for secret in self.secrets:
            if secret:
                s = s.replace(secret, '[redacted]')
        return s

    def run(self, *args):
        try:
            p = subprocess.run([self.exe, '-s', self.serial, *args], capture_output=True,
                               encoding='utf-8', errors='replace', timeout=15)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise AdbTransportError(self.redact(e)) from None
        if p.returncode:
            raise AdbTransportError(self.redact(p.stderr.strip() or p.stdout.strip() or 'ADB failed'))
        return p.stdout.strip()

    def status(self):
        raw = self.run('shell', 'dumpsys', 'activity', 'service', COMPONENT)
        for line in raw.splitlines():
            if 'FMWEATHER_JSON:' in line:
                try:
                    s = json.loads(line.split('FMWEATHER_JSON:', 1)[1])
                except ValueError:
                    raise RuntimeError('Invalid FM status JSON') from None
                tok = (s.get('digital_audio') or {}).get('token')
                if isinstance(tok, str) and tok not in self.secrets:
                    self.secrets.append(tok)
                if s.get('bridge_version') != '0.7.8':
                    raise RuntimeError('Expected FM Bridge 0.7.8 (7r8)')
                return s
        if re.search(r'(?im)^\s*No services (?:match|found)\b', raw):
            raise SnapshotAbsent('FM service not running')
        raise RuntimeError('FM snapshot missing or unreadable; refusing to assume service is absent')

    def command(self, action, *extra):
        self.seq += 1
        rid = 'dataset_' + uuid.uuid4().hex
        out = self.run('shell', 'am', 'startservice', '--user', '0', '-n', COMPONENT,
                       '--es', 'action', action, '--es', 'request_id', rid,
                       '--ei', 'sequence', str(self.seq), *extra)
        if re.search(r'error|exception|permission denial|not found', out, re.I):
            raise RuntimeError('ADB rejected command: '+action)
        deadline = time.monotonic()+12
        while time.monotonic() < deadline:
            try:
                s = self.status()
            except SnapshotAbsent:
                if action != 'status':
                    raise
                time.sleep(.25)
                continue
            for r in s.get('responses', []):
                if (r.get('request_id'), r.get('sequence'), r.get('action')) == (rid, self.seq, action):
                    if r.get('ok') is not True:
                        raise RuntimeError('FM command rejected: '+action)
                    return s
            time.sleep(.25)
        raise RuntimeError('FM command ACK unconfirmed: '+action)


def idle(s):
    d = s.get('digital_audio') or {}
    # API17 IDLE snapshot omits cleanup_unconfirmed. STOPPED must confirm it.
    return ((d.get('state') == 'IDLE' and d.get('cleanup_unconfirmed') in (None, False))
            or (d.get('state') == 'STOPPED' and d.get('cleanup_unconfirmed') is False))


def recover_orphan(adb, s, expected_previous=None, grace=12):
    """Stop only a verified stream with no connected client; never stop recordings."""
    if idle(s):
        return s
    d=s.get('digital_audio') or {}
    sid=d.get('session_id')
    if (d.get('mode')!='stream' or not isinstance(sid,str)
            or not re.fullmatch(r'[0-9a-fA-F-]{36}',sid)
            or (expected_previous is not None and sid!=expected_previous)):
        raise RuntimeError('Existing recording or unidentified/different session; refusing takeover')
    print('Previous stream found; checking whether its client disconnected...',flush=True)
    deadline=time.monotonic()+grace
    while True:
        d=s.get('digital_audio') or {}
        if d.get('session_id')!=sid or d.get('mode')!='stream':
            raise RuntimeError('Stream identity changed during recovery')
        if idle(s): return s
        if d.get('state') not in ('STARTING','RUNNING','STALLED','ERROR','STOPPING','STOPPED'):
            raise RuntimeError('Unknown previous stream state; refusing takeover')
        if d.get('stream_connected') is False: break
        if time.monotonic()>=deadline:
            raise RuntimeError('Previous stream still has a client or connection state is unknown; refusing takeover')
        time.sleep(.5); s=adb.status()
    print('Recovering disconnected stream via ADB...',flush=True)
    s=adb.command('audio_stream_stop')
    deadline=time.monotonic()+8
    while True:
        d=s.get('digital_audio') or {}
        if d.get('session_id')!=sid or d.get('mode')!='stream':
            raise RuntimeError('Stream identity changed during stop')
        if idle(s):
            print('Previous stream stopped; cleanup confirmed.',flush=True)
            return s
        if time.monotonic()>=deadline:
            raise RuntimeError('Previous stream cleanup still unconfirmed; refusing new capture')
        time.sleep(.25); s=adb.status()


def prepare_fm(adb, frequency, auto=True, recover=True, expected_previous=None):
    """Bootstrap when needed; recover only verified disconnected streams."""
    try:
        s = adb.status()
    except SnapshotAbsent:
        if not auto:
            raise RuntimeError('FM service not running; remove --no-prepare to start it via ADB') from None
        print('Starting FM Bridge service via ADB...', flush=True)
        s = adb.command('status')
    else:
        if not idle(s) and not recover:
            raise RuntimeError('Existing digital audio session; recovery disabled')
        if not idle(s):
            s=recover_orphan(adb,s,expected_previous)
        s = adb.command('status')
    if not idle(s):
        if not recover: raise RuntimeError('Existing digital audio session; recovery disabled')
        s=recover_orphan(adb,s,expected_previous)

    f = s.get('fm') or {}
    if f.get('on') is not True or f.get('frequency_khz') != frequency:
        if not auto:
            raise RuntimeError('FM is off or at a different frequency; remove --no-prepare')
        if f.get('on') is not True:
            print('Turning on FM via ADB...', flush=True)
            s = adb.command('start')
            if not idle(s) or (s.get('fm') or {}).get('on') is not True:
                raise RuntimeError('FM start or idle state not confirmed')
        if (s.get('fm') or {}).get('frequency_khz') != frequency:
            if not idle(s):
                raise RuntimeError('Digital audio not idle; cannot tune')
            print(f'Tuning to {frequency / 1000:g} MHz...', flush=True)
            s = adb.command('tune', '--el', 'frequency_khz', str(frequency))
        s = adb.command('status')
    f = s.get('fm') or {}
    if f.get('on') is not True or f.get('frequency_khz') != frequency or not idle(s):
        raise RuntimeError('FM state/frequency/idle verification failed')
    return s


def running(s, session=None):
    d = s.get('digital_audio') or {}
    if session is not None and d.get('session_id') != session:
        raise RuntimeError('Stream session changed; do not restart automatically')
    if d.get('state') != 'RUNNING' or d.get('mode') != 'stream' or d.get('cleanup_unconfirmed') is not False:
        raise RuntimeError('Stream not verified RUNNING')
    if (d.get('source'), d.get('sample_rate'), d.get('channels'), d.get('bits_per_sample'), d.get('encoding')) != (9, RATE, CHANNELS, 16, 'PCM_S16LE'):
        raise RuntimeError('Unexpected PCM source or format')
    if not isinstance(d.get('port'), int) or not 1 <= d['port'] <= 65535:
        raise RuntimeError('Invalid phone port')
    if not isinstance(d.get('session_id'), str) or not re.fullmatch(r'[0-9a-fA-F-]{36}', d['session_id']):
        raise RuntimeError('Invalid session ID')
    if not isinstance(d.get('token'), str) or not re.fullmatch(r'[0-9a-f]{32}', d['token']):
        raise RuntimeError('Invalid stream token')
    return d


def wait_running(adb, s, session):
    deadline = time.monotonic() + 12
    while True:
        d = s.get('digital_audio') or {}
        if d.get('session_id') != session:
            raise RuntimeError('Unexpected stream session')
        if d.get('state') == 'RUNNING':
            return running(s, session)
        if d.get('state') != 'STARTING' or time.monotonic() >= deadline:
            raise RuntimeError('Stream startup not confirmed')
        time.sleep(.25)
        s = adb.status()



def child_options():
    # Ctrl+C belongs to the recorder, not its encoder subprocesses.
    return {'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == 'nt' else {'start_new_session': True}


def media_tool(name, explicit=None):
    path = explicit or shutil.which(name)
    if not path:
        raise RuntimeError(name + ' not found; install FFmpeg or supply --'+name+' PATH')
    subprocess.run([path, '-version'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   check=True, timeout=15, **child_options())
    return path


def run_media(args, timeout=180):
    return subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          check=True, timeout=timeout, **child_options()).stdout


def probe_opus(ffprobe, path, expected_seconds=None):
    raw = run_media([ffprobe, '-v', 'error', '-show_entries',
                     'stream=codec_name,channels,duration,sample_rate', '-of', 'json', str(path)], 20)
    streams = json.loads(raw)['streams']
    if len(streams) != 1 or streams[0]['codec_name'] != 'opus' or streams[0]['channels'] != 2:
        raise RuntimeError('Output is not stereo Opus')
    duration = float(streams[0]['duration'])
    # Ogg Opus duration includes encoder pre-skip; capture frame counts are canonical.
    if expected_seconds is not None and abs(duration-expected_seconds) > .12:
        raise RuntimeError('Opus duration does not match input frame count')
    return duration


class OpusWriter:
    def __init__(self, path, ffmpeg, bitrate):
        self.errpath = path.with_suffix('.encoder.log')
        self.err = self.errpath.open('wb')
        try:
            self.proc = subprocess.Popen([ffmpeg, '-hide_banner', '-loglevel', 'error', '-nostdin',
                '-f', 's16le', '-ar', str(RATE), '-ac', str(CHANNELS), '-i', 'pipe:0',
                '-c:a', 'libopus', '-b:a', str(bitrate)+'k', '-vbr', 'on', '-application', 'audio',
                '-f', 'opus', '-n', str(path)], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                stderr=self.err, **child_options())
        except BaseException:
            self.err.close(); raise

    def writeframesraw(self, data):
        if self.proc.stdin.write(data) != len(data):
            raise RuntimeError('Short encoder input write')

    def close(self):
        try:
            self.proc.stdin.close()
            rc = self.proc.wait(timeout=30)
            if rc:
                raise RuntimeError('Opus encoder failed; see encoder log')
        except BaseException:
            if self.proc.poll() is None:
                self.proc.kill(); self.proc.wait()
            raise
        finally:
            self.err.close()
        if self.errpath.stat().st_size == 0:
            self.errpath.unlink()


def speech_spans(flags, min_voice=15, min_span=20, max_pause=8):
    """Flags at 30 ms. One-second activity bins (>=50% positive), bridge short pauses.
    Return spans in seconds and count of voiced seconds. Not semantic classification.
    """
    bins = {}
    for i, flag in enumerate(flags):
        sec = i*30//1000
        count, voice = bins.get(sec, (0,0))
        bins[sec] = (count+1, voice+bool(flag))
    active = [sec for sec,(n,v) in bins.items() if n>=15 and v/n>=.5]
    groups = []
    for sec in active:
        if not groups or sec-groups[-1][-1]-1 > max_pause:
            groups.append([sec])
        else:
            groups[-1].append(sec)
    duration = len(flags)*.03
    result=[]
    for g in groups:
        start,end=float(g[0]),min(duration,g[-1]+1.)
        voiced=sum(bool(v) for v in flags[int(start/.03):min(len(flags),ceildiv(int(end*1000),30))])*.03
        if end-start>=min_span and voiced>=min_voice:
            result.append((start,end,voiced))
    return result


def candidate_ranges(flags, duration, core_start, core_end, margin, limit=8):
    results=[]
    for start,end,voice in speech_spans(flags):
        if end<=core_start or start>=core_end:
            continue
        # Detection itself is bounded by the search window; context stays outside it.
        start=max(start,core_start); end=min(end,core_end)
        if end-start<20:
            continue
        # Recalculate voiced seconds after clipping to core.
        voice=sum(bool(v) for v in flags[int(start/.03):min(len(flags),int(end/.03))])*.03
        if voice<15:
            continue
        results.append({'detected_start_seconds':start,'detected_end_seconds':end,
                        'voiced_seconds':voice,'voice_fraction':min(1.,voice/(end-start)),
                        'clip_start_seconds':max(0.,start-margin),'clip_end_seconds':min(duration,end+margin),
                        'pre_margin_complete':start>=margin,'post_margin_complete':duration-end>=margin})
    # Keep all plausible spans in the report; rank clips by speech duration.
    ranked=sorted(results,key=lambda r:(-r['voiced_seconds'],r['detected_start_seconds']))
    for i,r in enumerate(ranked):
        r['rank']=i+1; r['selected_for_clip']=i<limit
    return sorted(ranked,key=lambda r:r['detected_start_seconds'])


class Detector:
    def __init__(self, directory, ffmpeg, ffprobe, bitrate, margin, pre, post, reserve=0):
        import webrtcvad
        self.vad_module=webrtcvad
        self.dir,self.ffmpeg,self.ffprobe,self.bitrate=directory,ffmpeg,ffprobe,bitrate
        self.margin,self.pre,self.post=margin,pre,post
        self.reserve=reserve
        self.q=queue.Queue(maxsize=4); self.errors=0; self.skipped=0
        self.thread=threading.Thread(target=self.worker,name='candidate-detector',daemon=True)
        self.thread.start()

    def report(self, info, **fields):
        path=self.dir/(Path(info['file']).stem+'.detection.json')
        path.write_text(json.dumps({'source_file':info['file'],'method':'WebRTC VAD mode 2 + hourly search; not verified meteorology',
            'bulletin_verified':False, 'target_hour':info['target_hour'], 'session_id':info['session_id'],
            'source_first_frame':info['first_frame'], 'source_end_frame_exclusive':info['end_frame_exclusive'],
            'margin_seconds':self.margin,**fields},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

    def submit(self, info):
        try: self.q.put_nowait(info)
        except queue.Full:
            self.skipped+=1; self.report(info,status='skipped_queue_full',candidates=[])

    def worker(self):
        while True:
            info=self.q.get()
            try:
                if info is None: return
                try: self.analyze(info)
                except Exception as exc:
                    self.errors+=1
                    # Do not include raw subprocess stderr/command in reports.
                    try: self.report(info,status='analysis_failed',error_type=type(exc).__name__,candidates=[])
                    except OSError: pass
                    print('WARNING: candidate analysis failed for '+info['file'],file=sys.stderr,flush=True)
            finally: self.q.task_done()

    def analyze(self, info):
        path=self.dir/info['file']
        rf=info.get('rf_quality')
        if rf is not None:
            start=dt.datetime.fromisoformat(info['estimated_start'])
            target=dt.datetime.fromisoformat(info['target_hour'])
            core_lo=max(0.,(target-start).total_seconds()-self.pre*60)
            core_hi=min(info['duration_seconds'],(target-start).total_seconds()+self.post*60)
            eligible=[(max(a,core_lo),min(b,core_hi)) for a,b in rf['good_intervals_seconds'] if min(b,core_hi)-max(a,core_lo)>=20]
            if not eligible:
                self.report(info,status='skipped_low_or_unknown_snr',rf_quality=rf,candidates=[])
                print('SKIP RF: '+info['file']+' | no >=20s eligible SNR interval',flush=True)
                return
        raw=run_media([self.ffmpeg,'-hide_banner','-loglevel','error','-nostdin','-i',str(path),
                       '-ac','1','-ar','16000','-f','s16le','pipe:1'])
        vad=self.vad_module.Vad(2); frame_bytes=960 # 30ms at 16kHz mono PCM16
        flags=([vad.is_speech(raw[i:i+frame_bytes],16000) for i in range(0,len(raw)-frame_bytes+1,frame_bytes)]
               if rf is None else [False]*(len(raw)//frame_bytes))
        duration=min(len(raw)/32000,info['duration_seconds'])
        actual_start=dt.datetime.fromisoformat(info['estimated_start'])
        target=dt.datetime.fromisoformat(info['target_hour'])
        core_start=max(0.,(target-actual_start).total_seconds()-self.pre*60)
        core_end=min(duration,(target-actual_start).total_seconds()+self.post*60)
        if rf is None:
            candidates=candidate_ranges(flags,duration,core_start,core_end,self.margin) if core_end>core_start else []
        else:
            # Analyze each good interval separately; never bridge a low/unknown RF interval.
            candidates=[]
            for lo,hi in eligible:
                lo=max(lo,core_start); hi=min(hi,core_end)
                if hi-lo>=20:
                    # Reset VAD at each eligible interval; only evaluate its own PCM.
                    local_vad=self.vad_module.Vad(2)
                    left=math.ceil(lo/.03); right=min(len(flags),math.floor(hi/.03))
                    masked=[False]*len(flags)
                    for i in range(left,right):
                        masked[i]=local_vad.is_speech(raw[i*frame_bytes:(i+1)*frame_bytes],16000)
                    candidates.extend(candidate_ranges(masked,duration,lo,hi,self.margin,limit=8))
            for i,c in enumerate(sorted(candidates,key=lambda r:(-r['voiced_seconds'],r['detected_start_seconds']))):
                c['rank']=i+1; c['selected_for_clip']=i<8
            candidates.sort(key=lambda r:r['detected_start_seconds'])
        clipdir=self.dir/'detected'; clipdir.mkdir(exist_ok=True)
        for i,c in enumerate(candidates,1):
            for key in ('detected_start','detected_end','clip_start','clip_end'):
                c[key+'_estimated_local']=(actual_start+dt.timedelta(seconds=c[key+'_seconds'])).isoformat(timespec='milliseconds')
                c[key+'_source_frame_estimate']=info['first_frame']+round(c[key+'_seconds']*RATE)
            if not c['selected_for_clip']: continue
            name=f'{path.stem}_candidate_{i:02d}.opus'
            partial=clipdir/(name+'.partial')
            length=c['clip_end_seconds']-c['clip_start_seconds']
            # Allow headroom for VBR and ongoing archive writing; never delete archive.
            if shutil.disk_usage(self.dir).free < self.reserve + max(16*1024**2, int(length*self.bitrate*1000/8*3)):
                c['clip_skipped_reason']='disk_reserve'; self.skipped+=1; continue
            run_media([self.ffmpeg,'-hide_banner','-loglevel','error','-nostdin','-ss',f"{c['clip_start_seconds']:.3f}",
                       '-i',str(path),'-t',f'{length:.3f}','-c:a','libopus','-b:a',str(self.bitrate)+'k',
                       '-vbr','on','-f','opus','-n',str(partial)])
            probe_opus(self.ffprobe,partial,length); partial.rename(clipdir/name)
            c['clip_file']='detected/'+name
            print('CANDIDATE (unverified): '+name+' | '+c['detected_start_estimated_local']+' -> '+c['detected_end_estimated_local'],flush=True)
        self.report(info,status='candidates_found' if candidates else 'no_candidate',
                    analysis_core_start_seconds=core_start,analysis_core_end_seconds=core_end,
                    vad_resolution_ms=1000,clips_reencoded_from_opus=True,rf_quality=rf,candidates=candidates)

    def finish(self):
        self.q.put(None); self.thread.join()


class Recorder:
    def __init__(self, directory, pre, post, reserve, session, frequency, ffmpeg="ffmpeg", ffprobe="ffprobe", bitrate=96, margin=30, detector=None, rf_monitor=None, tone=None):
        self.dir, self.pre, self.post = directory, pre, post
        self.reserve, self.session, self.frequency = reserve, session, frequency
        self.ffmpeg,self.ffprobe,self.bitrate,self.margin,self.detector=ffmpeg,ffprobe,bitrate,margin,detector
        self.rf_monitor=rf_monitor
        self.tone=tone; self.tone_count=0; self.tone_errors=0
        self.anchor_frame = self.anchor_ns = self.anchor_mono = None
        self.expected = None
        self.seg = None
        self.seq = 0
        self.total = self.gaps = 0
        self.files = 0
        self.last_obs = self.last_disk = 0
        self.logfile = (directory/'capture.jsonl').open('x', encoding='utf-8', buffering=1)
        if self.tone is not None: (directory/'time_signals.jsonl').touch(exist_ok=False)

    def log(self, event, **fields):
        self.logfile.write(json.dumps({'event':event,'logged_at':stamp(time.time_ns()), **fields}, ensure_ascii=False)+'\n')
        self.logfile.flush()

    def disk(self):
        if shutil.disk_usage(self.dir).free < self.reserve:
            raise RuntimeError('Free disk space below configured reserve')
        self.last_disk = time.monotonic()

    def estimate(self, frame):
        return self.anchor_ns + (frame-self.anchor_frame)*NS//RATE

    def frame_at(self, ns):
        return self.anchor_frame + ceildiv((ns-self.anchor_ns)*RATE, NS)

    def open_segment(self, first, window):
        self.disk()
        kind, hour, start, end = window
        self.seq += 1
        tag = dt.datetime.fromtimestamp(hour//NS).astimezone().strftime('%Y%m%d_%H%M%z')
        name = f'{tag}_{kind}_{self.seq:05d}'
        partial = self.dir/(name+'.partial.opus')
        w = OpusWriter(partial,self.ffmpeg,self.bitrate)
        self.seg = {'w':w,'path':partial,'name':name,'window':window,'first':first,'frames':0}
        self.log('segment_open', file=partial.name, kind=kind, target_hour=stamp(hour),
                 nominal_start=stamp(start), nominal_end=stamp(end), first_frame=first,
                 estimated_start=stamp(self.estimate(first)))
        print(f'[{stamp(time.time_ns())}] {kind}: {name}.opus', flush=True)

    def close_segment(self, reason):
        if self.seg is None:
            return
        s, self.seg = self.seg, None
        kind, hour, start, end = s['window']
        first, n = s['first'], s['frames']
        # Extremely short edge segments need enough samples for the resampler.
        # Explicitly label encoder tail padding; never count it as captured audio.
        padding=max(0,882-n) if reason!='write_error' and n>0 else 0
        if padding: s['w'].writeframesraw(b'\0'*(padding*FRAME_BYTES))
        s['w'].close()  # flush Opus encoder before rename
        # Probe finalized stream; keep failed/partial files for recovery.
        encoded_duration=probe_opus(self.ffprobe,s['path'],(n+padding)/RATE)
        final = self.dir/(s['name']+'.opus')
        if reason != 'write_error':
            s['path'].rename(final)
        else:
            final = s['path']
        complete = (reason == 'boundary' and first == self.frame_at(start)
                    and first+n == self.frame_at(end))
        info = {'file':final.name,'type':kind,'session_id':self.session,
                'expected_frequency_khz':self.frequency,'frequency_verified_at_start_only':True,'sample_rate':RATE,'channels':CHANNELS,
                'bits_per_sample':16,'target_hour':stamp(hour),'nominal_start':stamp(start),
                'nominal_end':stamp(end),'estimated_start':stamp(self.estimate(first)),
                'estimated_end_exclusive':stamp(self.estimate(first+n)),
                'first_frame':first,'end_frame_exclusive':first+n,'frames':n,
                'duration_seconds':n/RATE,'encoded_duration_seconds':encoded_duration,'encoder_tail_padding_frames':padding,'codec':'opus','encoded_sample_rate':48000,'bitrate_target_kbps':self.bitrate,'lossy':True,'window_complete':complete,'close_reason':reason,
                'timing':'host arrival anchored sample clock; not exact RF/UTC timestamp',
                'bulletin_boundary_verified':False,'audio_content_verified':False}
        if self.rf_monitor:
            info['rf_quality']=self.rf_monitor.summary(info)
            info['frequency_verified_at_start_only']=False
        (self.dir/(s['name']+'.json')).write_text(json.dumps(info,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        self.log('segment_close', **info)
        self.files += 1
        if self.detector and kind=='candidate' and reason!='write_error':
            self.detector.submit(info)

    def scan_tones(self, first, data):
        if self.tone is None: return
        try:
            matches=self.tone.feed(first,data)
        except Exception as exc:
            self.tone_errors+=1; self.tone=None
            self.log('time_signal_detector_failed',error_type=type(exc).__name__)
            print('WARNING: tone detector disabled; audio archive continues.',flush=True)
            return
        for match in matches:
            self.tone_count+=1
            lo=self.estimate(match['first_frame']); hi=self.estimate(match['end_frame_exclusive'])
            hour=((lo+1800*NS)//(3600*NS))*3600*NS
            fields=dict(match,session_id=self.session,estimated_start=stamp(lo),
                        estimated_end_exclusive=stamp(hi), nearest_hour=stamp(hour),
                        seconds_from_hour=(lo-hour)/NS,bulletin_verified=False)
            if self.rf_monitor:
                fields['rf_quality']=self.rf_monitor.summary(fields)
            self.log('time_signal_detected',**fields)
            with (self.dir/'time_signals.jsonl').open('a',encoding='utf-8') as file:
                file.write(json.dumps(fields,ensure_ascii=False)+'\n')
            print(f"TIME SIGNAL #{self.tone_count}: {stamp(lo)} -> {stamp(hi)} | 5 short + 1 long | bulletin unverified",flush=True)

    def feed(self, first, data, wall_ns, mono_ns):
        n = len(data)//FRAME_BYTES
        if not n or len(data)%FRAME_BYTES:
            raise ValueError('Invalid PCM alignment')
        if self.expected is not None and first < self.expected:
            raise ValueError('FMP1 frame sequence went backwards')
        if self.anchor_ns is None:
            self.anchor_frame = first
            self.anchor_ns = wall_ns - n*NS//RATE
            self.anchor_mono = mono_ns - n*NS//RATE
            self.log('clock_anchor', first_frame=first, estimated_start=stamp(self.anchor_ns),
                     initial_frame_offset=first, received_at=stamp(wall_ns))
        else:
            wall_offset = (wall_ns-self.anchor_ns)-(mono_ns-self.anchor_mono)
            if abs(wall_offset)>2*NS:
                self.log('host_clock_jump', delta_seconds=wall_offset/NS)
                raise RuntimeError('Host clock jumped by >2 seconds; restart for correct time labels')
        if self.expected is not None and first > self.expected:
            gap = first-self.expected
            self.gaps += gap
            self.close_segment('gap')
            self.log('frame_gap', missing_frames=gap, missing_seconds=gap/RATE,
                     from_frame=self.expected, to_frame_exclusive=first,
                     estimated_start=stamp(self.estimate(self.expected)), estimated_end=stamp(self.estimate(first)))
            print(f'WARNING: missing {gap} frames; new Opus segment, no synthetic silence', flush=True)
        if time.monotonic()-self.last_disk>=10:
            self.disk()
        if mono_ns-self.last_obs >= 60*NS or not self.last_obs:
            delta = (wall_ns-self.estimate(first+n))/NS
            self.log('clock_observation', frame_end=first+n, received_at=stamp(wall_ns),
                     estimated_end=stamp(self.estimate(first+n)), arrival_minus_estimate_seconds=delta)
            if abs(delta)>2:
                print(f'WARNING: arrival/sample-clock offset {delta:.2f}s; hour labels approximate',flush=True)
            self.last_obs = mono_ns
        pos = 0
        while pos<n:
            frame = first+pos
            window = window_for(self.estimate(frame),self.pre,self.post,self.margin)
            if self.seg is not None and self.seg['window'] != window:
                self.close_segment('boundary')
            if self.seg is None:
                self.open_segment(frame,window)
            count = min(n-pos, self.frame_at(window[3])-frame)
            if count<=0:
                raise RuntimeError('Invalid window boundary arithmetic')
            try:
                self.seg['w'].writeframesraw(data[pos*FRAME_BYTES:(pos+count)*FRAME_BYTES])
            except BaseException:
                self.close_segment('write_error')
                raise
            self.seg['frames']+=count
            self.total+=count
            self.scan_tones(frame,data[pos*FRAME_BYTES:(pos+count)*FRAME_BYTES])
            pos+=count
            if frame+count == self.frame_at(window[3]):
                self.close_segment('boundary')
        self.expected=first+n

    def finish(self, reason, stop_confirmed):
        try:
            self.close_segment(reason)
            self.log('run_end', reason=reason, received_frames=self.total, missing_frames=self.gaps,
                     opus_files=self.files, stop_confirmed=stop_confirmed,time_signals=self.tone_count,tone_detector_errors=self.tone_errors)
        finally:
            self.logfile.close()


def attach(adb, d):
    port = int(adb.run('forward','tcp:0','tcp:'+str(d['port'])))
    if not 1<=port<=65535:
        raise RuntimeError('Invalid host port')
    return port


def safe_stop(adb, session):
    s = adb.status()
    d = s.get('digital_audio') or {}
    if d.get('session_id') != session or d.get('mode') != 'stream':
        return False
    if d.get('state') not in ('RUNNING','STARTING','STALLED','ERROR','STOPPING','STOPPED'):
        return False
    if idle(s):
        return True
    # Only stop a session created and identified by this process.
    s = adb.command('audio_stream_stop')
    deadline=time.monotonic()+8
    while time.monotonic()<deadline:
        d=s.get('digital_audio') or {}
        if d.get('session_id')!=session or d.get('cleanup_unconfirmed') is True:
            return False
        if d.get('state')=='STOPPED' and d.get('cleanup_unconfirmed') is False:
            return True
        time.sleep(.25); s=adb.status()
    return False


def choose_adb(explicit):
    if explicit:
        return explicit
    found=shutil.which('adb')
    if found:
        return found
    win=Path(r'C:\platform-tools\adb.exe')
    if win.is_file():
        return str(win)
    raise RuntimeError('ADB not found; supply --adb PATH')


def read_serial(path):
    try:
        s=path.read_text(encoding='utf-8-sig').strip()
    except OSError:
        raise RuntimeError('Missing local serial TXT; create '+LOCAL_CONFIG+' beside the script') from None
    if not re.fullmatch(r'[A-Za-z0-9_.:-]{1,128}',s):
        raise RuntimeError('Serial TXT must contain exactly one ADB serial')
    return s


def wait_device(adb, grace=30):
    deadline=time.monotonic()+grace
    while True:
        try:
            if adb.run('get-state')=='device': return
        except AdbTransportError:
            pass
        if time.monotonic()>=deadline:
            raise AdbTransportError('Selected ADB device not online/authorized after bounded wait')
        print('Waiting for selected ADB device...',flush=True)
        time.sleep(2)


def connect_capture(port, session, token):
    sock=None
    try:
        sock=socket.create_connection(('127.0.0.1',port),timeout=5)
        sock.settimeout(5)
        handshake(sock,session,token)
        return sock
    except (OSError,EOFError) as exc:
        if sock is not None: sock.close()
        raise StreamTransportError(type(exc).__name__) from None
    except BaseException:
        if sock is not None: sock.close()
        raise


def read_capture(sock):
    try: return read_packet(sock)
    except (OSError,EOFError) as exc:
        raise StreamTransportError(type(exc).__name__) from None


def reconnect_ready(adb, session, original, grace=10):
    """Wait for same live session; return False when a new session is needed."""
    deadline=time.monotonic()+grace
    while True:
        try: s=adb.status()
        except SnapshotAbsent: return False
        except AdbTransportError:
            if time.monotonic()>=deadline: return False
            time.sleep(.5); continue
        d=s.get('digital_audio') or {}
        if idle(s): return False
        if d.get('session_id')!=session or d.get('mode')!='stream':
            raise RuntimeError('Different stream/recording appeared; refusing automatic recovery')
        if d.get('state') in ('STALLED','ERROR','STOPPING','STOPPED') or d.get('cleanup_unconfirmed') is True:
            return False
        new=running(s,session)
        if new['port']!=original['port'] or new['token']!=original['token']:
            raise RuntimeError('Stream identity changed')
        if new.get('stream_connected') is False: return True
        if time.monotonic()>=deadline:
            raise RuntimeError('Previous stream client still active; refusing takeover')
        time.sleep(.5)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--adb',help='ADB executable path')
    p.add_argument('--ffmpeg',help='FFmpeg executable path')
    p.add_argument('--ffprobe',help='FFprobe executable path')
    p.add_argument('--bitrate',type=int,default=48,help='Stereo Opus target kbit/s (VBR); 96 restores v5 quality target')
    p.add_argument('--margin-seconds',type=int,default=30,help='Context before/after candidate')
    p.add_argument('--no-detect',action='store_true',help='Archive only; disable tone and VAD detection')
    p.add_argument('--legacy-vad',action='store_true',help='Also run v5 VAD and create duplicate clips (off by default)')
    p.add_argument('--recovery-attempts',type=int,default=0,help='Fresh-session retry limit; 0 retries indefinitely on recoverable transport errors')
    p.add_argument('--serial-file',type=Path,default=Path(__file__).resolve().with_name(LOCAL_CONFIG))
    p.add_argument('--out',type=Path,default=default_output(),help='Recording root (default: captures beside script)')
    p.add_argument('--min-snr',type=float,default=15,help='Experimental raw SNR threshold for candidate analysis')
    p.add_argument('--rf-interval',type=float,default=2,help='RF status sampling interval in seconds (minimum 1)')
    p.add_argument('--pre-minutes',type=int,default=5)
    p.add_argument('--post-minutes',type=int,default=20)
    p.add_argument('--reserve-gib',type=float,default=2)
    p.add_argument('--frequency-khz',type=int,default=103000,help='Target station (default 103000); tune if needed')
    prepare=p.add_mutually_exclusive_group()
    prepare.add_argument('--prepare',dest='prepare',action='store_true',help='Start FM service/radio and tune if needed (default)')
    prepare.add_argument('--no-prepare',dest='prepare',action='store_false',help='Require FM already running at target frequency')
    p.set_defaults(prepare=True)
    p.add_argument('--no-recovery',action='store_true',help='Do not stop orphan streams or restart failed sessions')
    p.add_argument('--seconds',type=float,default=0,help='0: unlimited, positive: diagnostic run length')
    a=p.parse_args(argv)
    if not 0<=a.pre_minutes<60 or not 1<=a.post_minutes<=60 or not 0<=a.margin_seconds<=300 or (a.pre_minutes+a.post_minutes)*60+2*a.margin_seconds>=3600 or not 32<=a.bitrate<=256:
        p.error('Invalid window, margin or bitrate (32..256 kbit/s)')
    if not 87500<=a.frequency_khz<=108000 or a.frequency_khz%50:
        p.error('frequency must be 87500..108000 kHz in 50 kHz steps')
    if not (0<a.reserve_gib<1_000_000 and 0<=a.seconds<1e12):
        p.error('Invalid reserve or duration')
    if not math.isfinite(a.min_snr) or not 1<=a.rf_interval<=60:
        p.error('Invalid SNR threshold or RF interval (1..60 seconds)')
    if a.recovery_attempts<0: p.error("Invalid recovery limit")
    # Retry transport failures only; never override ownership/cleanup safety checks.
    deadline=time.monotonic()+a.seconds if a.seconds else None
    previous=None
    attempt=0
    while True:
        if deadline is not None:
            remaining=deadline-time.monotonic()
            if remaining<=0: return 1 if attempt else 0
            # Preserve finite duration for capture itself on the initial attempt.
            if attempt: a.seconds=remaining
        rc,restart=_capture_once(a,previous)
        if restart is None: return rc
        if a.no_recovery or (a.recovery_attempts and attempt>=a.recovery_attempts):
            print('Automatic recovery limit reached; inspect the phone/USB connection.',file=sys.stderr,flush=True)
            return 1
        previous=None if restart=="offline_before_start" else restart
        try:
            delay=(2,5,10,30,60)[min(attempt,4)]
            print(f'Automatic recovery: fresh session attempt {attempt+1} in {delay}s.',flush=True)
            time.sleep(delay if deadline is None else max(0,min(delay,deadline-time.monotonic())))
            attempt+=1
        except KeyboardInterrupt:
            return 0
    return 1


def _capture_once(a, previous=None):
    adb=None; rec=None; detector=None; rf_monitor=None; session=None; port=None; start_sent=False; stop_confirmed=False; reason='error'; rc=1; restart=None
    try:
        ffmpeg=media_tool('ffmpeg',a.ffmpeg)
        ffprobe=media_tool('ffprobe',a.ffprobe)
        # Confirm actual libopus support before contacting the phone.
        run_media([ffmpeg,'-hide_banner','-loglevel','error','-f','lavfi','-i','anullsrc=r=44100:cl=stereo',
                   '-t','0.1','-c:a','libopus','-f','opus','pipe:1'],20)
        if a.legacy_vad and not a.no_detect:
            try: import webrtcvad
            except ImportError: raise RuntimeError('Install detection dependency: python -m pip install webrtcvad-wheels') from None
        adb=Adb(choose_adb(a.adb),read_serial(a.serial_file))
        wait_device(adb,0 if a.no_recovery else 30)
        if adb.run('shell','getprop','ro.product.model').replace('_','-').upper()!='GT-I9060':
            raise RuntimeError('Expected GT-I9060 (Grand Neo)')
        prepare_fm(adb,a.frequency_khz,a.prepare,not a.no_recovery,previous)
        a.out.mkdir(parents=True,exist_ok=True)
        if shutil.disk_usage(a.out).free < a.reserve_gib*1024**3+1024**2:
            raise RuntimeError('Insufficient free disk space')
        directory=a.out/(dt.datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:8])
        directory.mkdir()
        start_sent=True
        s=adb.command('audio_stream_start')
        session=(s.get('digital_audio') or {}).get('session_id')
        if not isinstance(session,str) or not re.fullmatch(r'[0-9a-fA-F-]{36}',session):
            session=None; raise RuntimeError('Start ACK returned no valid session ID')
        d=wait_running(adb,s,session)
        if d.get('stream_connected') is not False:
            raise RuntimeError('Unexpected existing stream client')
        if a.legacy_vad and not a.no_detect:
            detector=Detector(directory,ffmpeg,ffprobe,a.bitrate,a.margin_seconds,a.pre_minutes,a.post_minutes,int(a.reserve_gib*1024**3))
        rf_monitor=RFMonitor(adb,directory,session,a.frequency_khz,a.min_snr,a.rf_interval)
        rec=Recorder(directory,a.pre_minutes,a.post_minutes,int(a.reserve_gib*1024**3),session,a.frequency_khz,
                     ffmpeg,ffprobe,a.bitrate,a.margin_seconds,detector,rf_monitor, None if a.no_detect else TimeSignalDetector())
        rec.log('run_start',version=VERSION,session_id=session,expected_frequency_khz=a.frequency_khz,frequency_verified_at_start_only=False,rf_interval_seconds=a.rf_interval,min_snr_raw=a.min_snr,
                candidate_pre_minutes=a.pre_minutes,candidate_post_minutes=a.post_minutes,
                codec='opus',bitrate_target_kbps=a.bitrate,margin_seconds=a.margin_seconds,detection_enabled=not a.no_detect,
                capture_policy='continuous; live time signal scanning; separate sessions on recovery',legacy_vad=a.legacy_vad,previous_session_id=previous)
        print(f'Output: {directory}\nContinuous capture: Ctrl+C to stop. No audio is discarded by hour windows.',flush=True)
        port=attach(adb,d)
        start=time.monotonic()
        reconnects=0
        rf_monitor.start()
        while True:
            try:
                with connect_capture(port,session,d['token']) as sock:
                    print('FMP1 connected.',flush=True)
                    while not a.seconds or time.monotonic()-start<a.seconds:
                        first,data=read_capture(sock)
                        rec.feed(first,data,time.time_ns(),time.monotonic_ns())
                    reason='duration'; rc=0; break
            except StreamTransportError as exc:
                rec.close_segment('disconnect')
                if rec.tone: rec.tone.reset()
                rec.log('disconnect', error=str(exc), attempt=reconnects)
                if a.no_recovery: raise
                reconnects+=1
                if reconnects>3 or not reconnect_ready(adb,session,d):
                    reason='transport_recovery'; restart=session
                    rec.log('fresh_session_requested',reason='transport_failure',missing_duration_unknown=True)
                    break
                rec.log('same_session_reconnect',attempt=reconnects)
                time.sleep(1)
    except KeyboardInterrupt:
        reason='user_stop'; rc=0; restart=None
        print('\nStopping capture...',flush=True)
    except Exception as exc:
        if isinstance(exc,AdbTransportError) and not a.no_recovery:
            if not start_sent:
                restart=previous or 'offline_before_start'; reason='transport_recovery'
            elif session is not None and port is None:
                restart=session; reason='transport_recovery'
        msg=adb.redact(exc) if adb else str(exc)
        print('ERROR: '+msg,file=sys.stderr,flush=True)
        if rec:
            try: rec.log('error',message=msg)
            except OSError: pass
    finally:
        # Stop polling before any stop command; one ADB command owner at a time.
        if rf_monitor and rf_monitor.thread.ident is not None:
            try: rf_monitor.finish()
            except KeyboardInterrupt:
                restart=None; rf_monitor.stop.set(); rf_monitor.thread.join()
            if rf_monitor.error:
                print('WARNING: RF telemetry incomplete',file=sys.stderr); rc=1
        # Close the Opus encoder before ADB operations.
        if rec:
            try: rec.close_segment(reason)
            except Exception as exc:
                rc=1; restart=None; print('Opus close failed; partial file retained',file=sys.stderr)
        if session is not None and adb:
            try: stop_confirmed=safe_stop(adb,session)
            except KeyboardInterrupt: restart=None; stop_confirmed=False
            except Exception: stop_confirmed=False
        if port is not None and adb:
            try: adb.run('forward','--remove','tcp:'+str(port))
            except KeyboardInterrupt:
                restart=None; rc=1; print('WARNING: own ADB forward cleanup interrupted',file=sys.stderr)
            except Exception:
                rc=1; print('WARNING: own ADB forward cleanup failed',file=sys.stderr)
        if start_sent and not stop_confirmed:
            rc=1; print('WARNING: stream stop not confirmed; new capture requires verified cleanup.',file=sys.stderr)
        if detector:
            try:
                print('Finishing queued candidate analysis...',flush=True)
                detector.finish()
                if detector.errors or detector.skipped:
                    rc=1
                    print(f'WARNING: candidate analysis failures={detector.errors}, skipped={detector.skipped}',file=sys.stderr)
            except KeyboardInterrupt:
                rc=1; restart=None; print('WARNING: candidate analysis interrupted; archive remains',file=sys.stderr)
        if rec:
            if rec.total == 0 or rec.tone_errors:
                rc=1
            try: rec.finish(reason,stop_confirmed)
            except Exception:
                rc=1; restart=None; print('WARNING: final metadata write failed',file=sys.stderr)
            print(f'Frames saved: {rec.total}; known missing: {rec.gaps}; Opus files: {rec.files}; time signals: {rec.tone_count}; stop confirmed: {stop_confirmed}',flush=True)
    return rc,restart


def run_cli():
    # Windows: keep system awake while recording, without keeping display lit.
    kernel=None
    if os.name=='nt':
        try:
            import ctypes
            kernel=ctypes.windll.kernel32
            if not kernel.SetThreadExecutionState(0x80000001):
                kernel=None; print('WARNING: Windows sleep prevention unavailable.')
            else: print('Windows automatic sleep prevention active (display may turn off).')
        except Exception:
            kernel=None; print('WARNING: Windows sleep prevention unavailable.')
    try:
        return main()
    except KeyboardInterrupt:
        return 0
    finally:
        if kernel is not None: kernel.SetThreadExecutionState(0x80000000)

if __name__=='__main__':
    raise SystemExit(run_cli())
