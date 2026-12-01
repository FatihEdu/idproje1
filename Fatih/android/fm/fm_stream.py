#!/usr/bin/env python3
"""FMP1 live socket client; WAV output is optional diagnostic, not phone-side recording."""
import argparse, json, socket, struct, subprocess, time, uuid, wave, re
from pathlib import Path

COMPONENT = 'com.fmweather.grandneo.bridge07/.FmService'
HEADER = struct.Struct('!qI')
RATE, CHANNELS = 44100, 2

def exact(sock, size):
    parts = bytearray()
    while len(parts) < size:
        b = sock.recv(size-len(parts))
        if not b: raise EOFError('stream disconnected')
        parts.extend(b)
    return bytes(parts)

def chunks(sock, session, token):
    if not re.fullmatch(r'[0-9a-f]{32}', token): raise ValueError('invalid token')
    sock.sendall((token+'\n').encode('ascii'))
    hello = ('FMP1 '+session+'\n').encode('ascii')
    if exact(sock,len(hello)) != hello: raise ValueError('session mismatch')
    end = None
    while True:
        first, n = HEADER.unpack(exact(sock,HEADER.size))
        if first < 0 or not 0 < n <= 8192 or n % 4 or (end is not None and first < end):
            raise ValueError('invalid PCM block')
        data = exact(sock,n)
        gap = 0 if end is None else first-end
        end = first+n//4
        yield first, gap, data

class Adb:
    def __init__(self, exe, serial): self.exe,self.serial,self.seq=exe,serial,0
    def run(self,*args):
        r=subprocess.run([self.exe,'-s',self.serial,*args],capture_output=True,text=True,timeout=15,encoding='utf-8',errors='replace')
        if r.returncode: raise RuntimeError(r.stderr or r.stdout)
        return r.stdout
    def status(self):
        text=self.run('shell','dumpsys','activity','service',COMPONENT)
        for line in text.splitlines():
            if 'FMWEATHER_JSON:' in line: return json.loads(line.split('FMWEATHER_JSON:',1)[1])
        raise RuntimeError('FM service snapshot absent')
    def command(self,action):
        self.seq+=1; rid='r8_'+uuid.uuid4().hex
        out=self.run('shell','am','startservice','--user','0','-n',COMPONENT,'--es','action',action,'--es','request_id',rid,'--ei','sequence',str(self.seq))
        if 'Error' in out or 'Exception' in out: raise RuntimeError(out)
        deadline=time.monotonic()+12
        while time.monotonic()<deadline:
            s=self.status()
            for r in s.get('responses',[]):
                if r.get('request_id')==rid and r.get('sequence')==self.seq and r.get('action')==action:
                    if r.get('ok') is not True: raise RuntimeError(str(r))
                    return s
            time.sleep(.25)
        raise TimeoutError('command acknowledgment missing')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--adb',default='adb');p.add_argument('--serial',required=True);p.add_argument('--seconds',type=int,default=60);p.add_argument('--out',default='FM_r8_capture.wav');a=p.parse_args()
    if not 5<=a.seconds<=3600:p.error('seconds must be 5..3600')
    adb=Adb(a.adb,a.serial);port=None;started=False;may_have_started=False;ok=False;report={'result':'INCOMPLETE','frames':0,'gap_frames':0,'first_frame':None,'last_frame_exclusive':None,'stop_confirmed':False}
    try:
        s=adb.status()
        if s.get('bridge_version')!='0.7.8':raise RuntimeError('expected FM 0.7.8')
        s=adb.command('status')
        if not (s.get('fm') or {}).get('on'):raise RuntimeError('start FM manually before test')
        if (s.get('digital_audio') or {}).get('state') not in ('IDLE','STOPPED'):raise RuntimeError('stop previous digital session first')
        may_have_started=True
        s=adb.command('audio_stream_start');started=True;session=s['digital_audio']['session_id'];deadline=time.monotonic()+10
        while True:
            d=s['digital_audio']
            if d.get('session_id')!=session or d.get('state') in ('ERROR','STOPPED','STALLED','STOPPING'):raise RuntimeError(str(d))
            if d.get('state')=='RUNNING':break
            if time.monotonic()>deadline:raise TimeoutError('capture startup')
            time.sleep(.25);s=adb.status()
        if (d['sample_rate'],d['channels'],d['bits_per_sample'])!=(44100,2,16):raise ValueError('PCM format mismatch')
        port=int(adb.run('forward','tcp:0','tcp:'+str(d['port'])).strip())
        report['session_id']=session;start=time.monotonic()
        with socket.create_connection(('127.0.0.1',port),timeout=5) as sock, wave.open(a.out,'wb') as w:
            sock.settimeout(5);w.setnchannels(2);w.setsampwidth(2);w.setframerate(44100)
            for first,gap,data in chunks(sock,session,d['token']):
                if report['first_frame'] is None:report['first_frame']=first
                report['frames']+=len(data)//4;report['gap_frames']+=gap;report['last_frame_exclusive']=first+len(data)//4
                w.writeframesraw(data)
                if time.monotonic()-start>=a.seconds:break
        report['elapsed_seconds']=time.monotonic()-start
        report['before_stop']=dict(adb.status()['digital_audio']);report['before_stop'].pop('token',None)
        ok=report['gap_frames']==0 and report['frames']>=RATE*a.seconds*.90 and report['before_stop']['session_id']==session and report['before_stop']['state']=='RUNNING'
        report['result']='STREAM_CAPTURED_UNVERIFIED' if ok else 'STREAM_GAP_OR_RATE_FAILURE'
    except (Exception,KeyboardInterrupt) as e:
        report['error']=str(e) or type(e).__name__
    finally:
        if started and 'error' not in report:
            try:
                s=adb.command('audio_stream_stop');report['after_stop']=s['digital_audio'];report['stop_confirmed']=s['digital_audio']['state']=='STOPPED' and not s['digital_audio']['cleanup_unconfirmed']
            except Exception as e:report['stop_error']=str(e)
        if port is not None:
            try:adb.run('forward','--remove','tcp:'+str(port))
            except Exception as e:report['forward_cleanup_error']=str(e)
        if may_have_started and not report['stop_confirmed']:report['cleanup_warning']='Stop not confirmed; do not retry automatically. Use FM UI Digital stop after connection stable.'
        if ok and not report['stop_confirmed']:report['result']='STOP_UNCONFIRMED'
        report['fm_audio_verified']=False
        path=Path(a.out).with_suffix('.json');path.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report,indent=2));print('WAV requires listening; report:',path)
    return 0 if ok and report['stop_confirmed'] else 1

if __name__=='__main__':raise SystemExit(main())
