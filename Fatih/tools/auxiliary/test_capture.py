import datetime as dt
import json, socket, struct, tempfile, threading, unittest, math
from pathlib import Path
import fm_continuous_capture as m

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.dir=Path(self.tmp.name)
        self.hour=int(dt.datetime(2026,12,1,18,0).timestamp())*m.NS
    def tearDown(self): self.tmp.cleanup()
    def rec(self): return m.Recorder(self.dir,5,20,0,'00000000-0000-0000-0000-000000000000',103000,margin=0)
    def test_schedule(self):
        h=self.hour; minute=60*m.NS
        self.assertEqual(m.window_for(h-5*minute-1,5,20)[0],'between')
        self.assertEqual(m.window_for(h-5*minute,5,20),('candidate',h,h-5*minute,h+20*minute))
        self.assertEqual(m.window_for(h+20*minute,5,20),('between',h,h+20*minute,h+55*minute))
        self.assertEqual(m.window_for(h+55*minute,5,20)[1],h+60*minute)
    def test_boundary_exact_frames(self):
        r=self.rec(); boundary=self.hour-5*60*m.NS; n=4410
        r.feed(100,b'\0'*(n*4),boundary+50_000_000,10*m.NS);r.finish('user_stop',True)
        infos=sorted([json.loads(p.read_text()) for p in self.dir.glob('*.json')],key=lambda x:x['first_frame'])
        self.assertEqual([i['frames'] for i in infos],[2205,2205]);self.assertEqual([i['type'] for i in infos],['between','candidate'])
        self.assertEqual(len(list(self.dir.glob('*.opus'))),2)
        for i in infos: m.probe_opus('ffprobe',self.dir/i['file'],i['duration_seconds'])
    def test_tiny_segment_explicit_padding(self):
        r=self.rec(); r.feed(0,b'\0'*20,self.hour,10*m.NS);r.finish('user_stop',True)
        info=json.loads(next(self.dir.glob('*.json')).read_text())
        self.assertEqual(info['frames'],5);self.assertEqual(info['encoder_tail_padding_frames'],877)
        self.assertEqual(r.total,5);m.probe_opus('ffprobe',self.dir/info['file'],.02)
    def test_gap(self):
        r=self.rec(); w=self.hour; n=4410
        r.feed(10,b'\0'*(n*4),w,10*m.NS);r.feed(10+n+8,b'\0'*(n*4),w+100_000_000,10*m.NS+100_000_000)
        r.finish('duration',True)
        self.assertEqual(r.gaps,8);self.assertEqual(r.total,2*n);self.assertEqual(len(list(self.dir.glob('*.opus'))),2)
        self.assertTrue(any(json.loads(l)['event']=='frame_gap' for l in (self.dir/'capture.jsonl').read_text().splitlines()))
    def test_backwards(self):
        r=self.rec();r.feed(10,b'\0'*17640,self.hour,10*m.NS)
        with self.assertRaises(ValueError): r.feed(11,b'\0'*8,self.hour,10*m.NS)
        r.finish('error',False)
    def test_clock_jump(self):
        r=self.rec();r.feed(0,b'\0'*17640,self.hour,10*m.NS)
        with self.assertRaises(RuntimeError): r.feed(4410,b'\0'*8,self.hour+3*m.NS,10*m.NS)
        r.finish('error',False)
    def test_padded_schedule(self):
        h=self.hour; ns=m.NS
        self.assertEqual(m.window_for(h-330*ns,5,20,30),('candidate',h,h-330*ns,h+1230*ns))
        self.assertEqual(m.window_for(h+1230*ns,5,20,30)[0],'between')
    def test_candidate_margins(self):
        flags=[40<=i*.03<80 for i in range(5000)]
        c=m.candidate_ranges(flags,150,0,150,30)[0]
        self.assertEqual((c['detected_start_seconds'],c['detected_end_seconds']),(40,80))
        self.assertEqual((c['clip_start_seconds'],c['clip_end_seconds']),(10,110))
        self.assertTrue(c['pre_margin_complete'] and c['post_margin_complete'])
    def test_candidate_truncated_margin(self):
        flags=[5<=i*.03<45 for i in range(2000)]
        c=m.candidate_ranges(flags,60,0,60,30)[0]
        self.assertEqual((c['clip_start_seconds'],c['clip_end_seconds']),(0,60))
        self.assertFalse(c['pre_margin_complete'] or c['post_margin_complete'])
    def test_no_candidate(self):
        self.assertEqual(m.candidate_ranges([False]*2000,60,0,60,30),[])
        self.assertEqual(m.candidate_ranges([True]*1000,30,30,60,30),[])
    def test_short_pause_merge(self):
        flags=[10<=i*.03<25 or 29<=i*.03<45 for i in range(3000)]
        self.assertEqual(len(m.candidate_ranges(flags,90,0,90,30)),1)
    def test_detector_silence(self):
        p=self.dir/'silent.opus'; m.run_media(['ffmpeg','-hide_banner','-loglevel','error','-f','lavfi','-i','anullsrc=r=44100:cl=stereo','-t','2','-c:a','libopus','-f','opus',str(p)])
        d=m.Detector(self.dir,'ffmpeg','ffprobe',96,30,5,20)
        d.submit({'file':p.name,'duration_seconds':2,'estimated_start':m.stamp(self.hour),'target_hour':m.stamp(self.hour),'first_frame':0,'end_frame_exclusive':88200,'session_id':'test'})
        d.finish();self.assertEqual(d.errors,0)
        self.assertEqual(json.loads((self.dir/'silent.detection.json').read_text())['status'],'no_candidate')
    def test_detector_extracts_actual_opus(self):
        # Exercise actual ffmpeg decode and clip creation with deterministic simulated VAD.
        p=self.dir/'source.opus';m.run_media(['ffmpeg','-hide_banner','-loglevel','error','-f','lavfi','-i','anullsrc=r=44100:cl=stereo','-t','110','-c:a','libopus','-f','opus',str(p)])
        d=m.Detector(self.dir,'ffmpeg','ffprobe',96,30,5,20)
        class FakeVad:
            def __init__(self,*args): self.i=0
            def is_speech(self,*args):
                flag=40<=self.i*.03<70; self.i+=1; return flag
        from unittest.mock import patch
        with patch.object(d.vad_module,'Vad',FakeVad):
            d.submit({'file':p.name,'duration_seconds':110,'estimated_start':m.stamp(self.hour),'target_hour':m.stamp(self.hour),'first_frame':123,'end_frame_exclusive':123+110*m.RATE,'session_id':'test'})
            d.finish()
        self.assertEqual(d.errors,0)
        report=json.loads((self.dir/'source.detection.json').read_text()); self.assertFalse(report['bulletin_verified'])
        c=report['candidates'][0]; self.assertEqual((c['clip_start_seconds'],c['clip_end_seconds']),(10,100))
        self.assertEqual(c['detected_start_source_frame_estimate'],123+40*m.RATE)
        m.probe_opus('ffprobe',self.dir/c['clip_file'],90)
    def test_handshake_and_fragmentation(self):
        session='00000000-0000-0000-0000-000000000000'; token='a'*32
        a,b=socket.socketpair(); payload=b'\x11'*16
        def sender():
            with b:
                assert m.exact(b,33)==(token+'\n').encode()
                for x in ('FMP1 '+session+'\n').encode()+m.HEADER.pack(15,len(payload))+payload: b.sendall(bytes([x]))
        t=threading.Thread(target=sender);t.start()
        with a:
            m.handshake(a,session,token);self.assertEqual(m.read_packet(a),(15,payload))
            with self.assertRaises(EOFError): m.read_packet(a)
        t.join()
    def test_bad_header(self):
        for first,n in [(-1,4),(1,0),(0,8196),(0,6)]:
            a,b=socket.socketpair()
            with a,b:
                b.sendall(m.HEADER.pack(first,n))
                with self.assertRaises(ValueError): m.read_packet(a)
    def test_redact(self):
        a=m.Adb('adb','FAKE123');a.secrets.append('a'*32)
        self.assertEqual(a.redact('FAKE123 '+ 'a'*32),'[redacted] [redacted]')
    def test_safe_stop_different_session(self):
        class Fake:
            def status(self): return {'digital_audio':{'session_id':'other','mode':'stream'}}
            def command(self,*args): raise AssertionError('must not send stop')
        self.assertFalse(m.safe_stop(Fake(),'ours'))
    def test_safe_stop_owned(self):
        class Fake:
            def status(self): return {'digital_audio':{'session_id':'ours','mode':'stream','state':'RUNNING','cleanup_unconfirmed':False}}
            def command(self,*args):
                assert args==('audio_stream_stop',)
                return {'digital_audio':{'session_id':'ours','mode':'stream','state':'STOPPED','cleanup_unconfirmed':False}}
        self.assertTrue(m.safe_stop(Fake(),'ours'))
    def test_serial_file(self):
        p=self.dir/'local.txt';p.write_text('EXAMPLE123\n');self.assertEqual(m.read_serial(p),'EXAMPLE123')
        p.write_text('EXAMPLE123\nEXAMPLE456');self.assertRaises(RuntimeError,m.read_serial,p)

    def test_end_to_end_fake_adb(self):
        from unittest.mock import patch
        import time
        session='00000000-0000-0000-0000-000000000000';token='b'*32
        server=socket.socket();server.bind(('127.0.0.1',0));server.listen(1)
        port=server.getsockname()[1];sent=[]
        def sender():
            try:
                with server:
                    conn,_=server.accept()
                    with conn:
                        assert m.exact(conn,33)==(token+'\n').encode()
                        conn.sendall(('FMP1 '+session+'\n').encode())
                        for i in range(100):
                            try: conn.sendall(m.HEADER.pack(i*441,1764)+b'\x12'*1764)
                            except OSError: break
                            time.sleep(.01)
            except OSError: pass
        t=threading.Thread(target=sender,daemon=True);t.start()
        class Fake:
            def __init__(self,*args): self.state='IDLE'
            def redact(self,e): return str(e)
            def run(self,*args):
                if args==('get-state',): return 'device'
                if args==('shell','getprop','ro.product.model'): return 'GT-I9060'
                if args[:2]==('forward','tcp:0'): return str(port)
                if args[:2]==('forward','--remove'): sent.append('remove');return ''
                raise AssertionError(args)
            def status(self):
                d={'state':self.state,'cleanup_unconfirmed':False}
                if self.state!='IDLE': d.update(session_id=session,mode='stream',source=9,sample_rate=44100,channels=2,bits_per_sample=16,encoding='PCM_S16LE',port=port,token=token,stream_connected=False)
                return {'fm':{'on':True,'frequency_khz':103000,'snr_raw':18,'rssi_raw':-80},'digital_audio':d,'status_age_ms':20,'status_error':None}
            def command(self,action,*args):
                sent.append(action)
                if action=='audio_stream_start': self.state='RUNNING'
                if action=='audio_stream_stop': self.state='STOPPED'
                return self.status()
        serial=self.dir/'local.txt';serial.write_text('FAKE123')
        with patch.object(m,'Adb',Fake):
            code=m.main(['--adb','fake','--serial-file',str(serial),'--out',str(self.dir/'out'),'--seconds','0.25','--no-detect','--reserve-gib','0.00001'])
        t.join(2)
        self.assertEqual(code,0);self.assertEqual(sent[:2],['status','audio_stream_start']); self.assertEqual(sent[-2:],['audio_stream_stop','remove']); self.assertTrue(all(x=='status' for x in sent[2:-2])); self.assertTrue(sent[2:-2])
        rf=list((self.dir/'out').rglob('rf_metrics.jsonl'));self.assertEqual(len(rf),1)
        rows=[json.loads(x) for x in rf[0].read_text().splitlines()];self.assertEqual(rows[0]['snr_raw'],18);self.assertNotIn(token,rf[0].read_text());self.assertNotIn('FAKE123',rf[0].read_text())
        logs=list((self.dir/'out').rglob('capture.jsonl'));self.assertEqual(len(logs),1)
        log=logs[0].read_text();self.assertNotIn(token,log);self.assertNotIn('FAKE123',log)
        self.assertTrue(json.loads(log.splitlines()[-1])['stop_confirmed'])
        self.assertGreater(json.loads(log.splitlines()[-1])['received_frames'],0)

class PreparationTests(unittest.TestCase):
    class Fake:
        def __init__(self, absent=False, on=False, frequency=99900, state='IDLE'):
            self.absent, self.on, self.frequency, self.state = absent, on, frequency, state
            self.calls=[]
        def status(self):
            if self.absent:
                raise m.SnapshotAbsent('missing')
            return {'fm':{'on':self.on,'frequency_khz':self.frequency},
                    'digital_audio':{'state':self.state,'cleanup_unconfirmed':False}}
        def command(self, action,*args):
            self.calls.append((action,*args))
            self.absent=False
            if action=='start': self.on=True
            if action=='tune': self.frequency=int(args[-1])
            return self.status()
    def test_cold_start(self):
        f=self.Fake(absent=True)
        m.prepare_fm(f,103000)
        self.assertEqual(f.calls,[('status',),('start',),('tune','--el','frequency_khz','103000'),('status',)])
    def test_already_on(self):
        f=self.Fake(on=True,frequency=103000)
        m.prepare_fm(f,103000)
        self.assertEqual(f.calls,[('status',)])
    def test_only_tune(self):
        f=self.Fake(on=True)
        m.prepare_fm(f,103000)
        self.assertEqual(f.calls,[('status',),('tune','--el','frequency_khz','103000'),('status',)])
    def test_active_refused(self):
        f=self.Fake(on=True,state='RUNNING')
        with self.assertRaises(RuntimeError): m.prepare_fm(f,103000)
        self.assertEqual(f.calls,[])
    def test_active_after_bootstrap_refused(self):
        f=self.Fake(absent=True,on=True,state='RUNNING')
        with self.assertRaises(RuntimeError): m.prepare_fm(f,103000)
        self.assertEqual(f.calls,[('status',)])
    def test_no_prepare(self):
        for f in (self.Fake(absent=True),self.Fake(on=False),self.Fake(on=True)):
            with self.assertRaises(RuntimeError): m.prepare_fm(f,103000,False)
            self.assertNotIn(('start',),f.calls)
            self.assertFalse(any(c[0]=='tune' for c in f.calls))
    def test_missing_snapshot_not_permission_error(self):
        from unittest.mock import patch
        a=m.Adb('adb','FAKE')
        with patch.object(a,'run',return_value='ACTIVITY MANAGER SERVICES (dumpsys activity services)\n  No services match: com.fmweather.grandneo.bridge07/.FmService'):
            with self.assertRaises(m.SnapshotAbsent): a.status()
        for raw in ('Permission Denial', 'FMWEATHER_JSON: nope', 'unrecognized output'):
            with patch.object(a,'run',return_value=raw):
                with self.assertRaises(RuntimeError) as ctx: a.status()
                self.assertNotIsInstance(ctx.exception,m.SnapshotAbsent)
    def test_status_ack_after_cold_start(self):
        from unittest.mock import patch
        a=m.Adb('adb','FAKE'); calls=[]
        def run(*args):
            if args[:3]==('shell','am','startservice'):
                calls.append(args);return 'Starting service: Intent'
            if len(calls)==1:
                calls.append('poll');return 'No services match: test'
            rid=calls[0][calls[0].index('request_id')+1]
            return 'FMWEATHER_JSON: '+json.dumps({'bridge_version':'0.7.8','responses':[{'request_id':rid,'sequence':1,'action':'status','ok':True}]})
        with patch.object(a,'run',side_effect=run):
            self.assertEqual(a.command('status')['bridge_version'],'0.7.8')
        self.assertEqual(len(calls),2)
    def test_stop_unconfirmed_refused(self):
        self.assertFalse(m.idle({'digital_audio':{'state':'STOPPED'}}))
        self.assertFalse(m.idle({'digital_audio':{'state':'STOPPED','cleanup_unconfirmed':True}}))
        self.assertTrue(m.idle({'digital_audio':{'state':'IDLE'}}))

class RFTests(unittest.TestCase):
    def snapshot(self):
        return {'fm':{'on':True,'frequency_khz':103000,'snr_raw':5,'rssi_raw':-95},'digital_audio':{'state':'RUNNING','mode':'stream','session_id':'x','cleanup_unconfirmed':False},'status_age_ms':100,'status_error':None}
    def test_fresh_measurement(self):
        r=m.rf_measurement(self.snapshot(),'x',103000);self.assertEqual((r['snr_raw'],r['rssi_raw']),(5,-95))
    def test_reject_stale_wrong_session_frequency(self):
        for key,value in [('status_age_ms',5000),('status_error','err')]:
            s=self.snapshot();s[key]=value
            with self.assertRaises(ValueError):m.rf_measurement(s,'x',103000)
        with self.assertRaises(ValueError):m.rf_measurement(self.snapshot(),'y',103000)
        with self.assertRaises(ValueError):m.rf_measurement(self.snapshot(),'x',101000)
    def test_unknown_snr_not_zero(self):
        s=self.snapshot();s['fm']['snr_raw']=None
        with self.assertRaises(ValueError):m.rf_measurement(s,'x',103000)
    def test_coverage_low_unknown_and_good(self):
        rows=[{'epoch_s':0,'snr_raw':5,'rssi_raw':-95},{'epoch_s':2,'snr_raw':16},{'epoch_s':4,'snr_raw':20},{'epoch_s':6,'snr_raw':None},{'epoch_s':12,'snr_raw':18}]
        r=m.rf_coverage(rows,0,20,15,5)
        self.assertEqual(r['good_intervals_seconds'],[[2,6],[12,17]])
        self.assertEqual((r['good_seconds'],r['low_seconds'],r['unknown_seconds']),(9,2,9))
    def test_empty_coverage(self):
        r=m.rf_coverage([],0,30,15,5);self.assertEqual(r['unknown_seconds'],30);self.assertEqual(r['good_seconds'],0)
    def test_clipped_coverage(self):
        r=m.rf_coverage([{'epoch_s':0,'snr_raw':18}],2,7,15,5);self.assertEqual(r['good_intervals_seconds'],[[0,3]])
    def test_no_downloads_default(self):
        self.assertEqual(m.default_output(),Path(m.__file__).resolve().parent/'captures')
    def test_gate_skips_decoder_for_low_snr(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            d=m.Detector(Path(tmp),'ffmpeg','ffprobe',96,30,5,20)
            t=m.stamp(0); info={'file':'x.opus','duration_seconds':60,'estimated_start':t,'target_hour':t,'first_frame':0,'end_frame_exclusive':60*m.RATE,'session_id':'x','rf_quality':{'good_intervals_seconds':[]}}
            with patch.object(m,'run_media',side_effect=AssertionError('must not decode')):d.submit(info);d.finish()
            self.assertEqual(d.errors,0); self.assertEqual(json.loads((Path(tmp)/'x.detection.json').read_text())['status'],'skipped_low_or_unknown_snr')
    def test_gate_separate_good_ranges(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            d=m.Detector(Path(tmp),'ffmpeg','ffprobe',96,0,5,20)
            t=m.stamp(0); info={'file':'x.opus','duration_seconds':80,'estimated_start':t,'target_hour':t,'first_frame':0,'end_frame_exclusive':80*m.RATE,'session_id':'x','rf_quality':{'good_intervals_seconds':[[0,35],[40,80]]}}
            class Vad:
                def __init__(self,*a):pass
                def is_speech(self,*a):return True
            with patch.object(d.vad_module,'Vad',Vad), patch.object(m,'run_media',return_value=b'\0'*(80*32000)), patch.object(m.shutil,'disk_usage') as disk:
                disk.return_value.free=0;d.submit(info);d.finish()
            r=json.loads((Path(tmp)/'x.detection.json').read_text()); self.assertEqual(d.errors,0); self.assertEqual(len(r['candidates']),2)
            self.assertLessEqual(r['candidates'][0]['detected_end_seconds'],35);self.assertGreaterEqual(r['candidates'][1]['detected_start_seconds'],40)

class RecoveryTests(unittest.TestCase):
    SID='11111111-1111-1111-1111-111111111111'
    OTHER='22222222-2222-2222-2222-222222222222'
    def snapshot(self, state='RUNNING', connected=False, mode='stream', cleanup=False, sid=None):
        return {'fm':{'on':True,'frequency_khz':103000},'digital_audio':{
            'state':state,'session_id':sid or self.SID,'mode':mode,'stream_connected':connected,
            'cleanup_unconfirmed':cleanup,'source':9,'sample_rate':44100,'channels':2,
            'bits_per_sample':16,'encoding':'PCM_S16LE','port':23456,'token':'a'*32}}
    def fake(self, initial, stopped=None):
        from unittest.mock import Mock
        f=Mock(); f.status.return_value=initial
        def command(action,*args):
            if action=='audio_stream_stop': f.status.return_value=stopped or self.snapshot('STOPPED')
            return f.status.return_value
        f.command.side_effect=command; return f
    def test_orphan_auto_stopped(self):
        f=self.fake(self.snapshot())
        self.assertTrue(m.idle(m.prepare_fm(f,103000)))
        self.assertEqual([c.args for c in f.command.call_args_list],[('audio_stream_stop',),('status',)])
    def test_orphan_error_state_cleanup_retry(self):
        f=self.fake(self.snapshot('ERROR',cleanup=True))
        self.assertTrue(m.idle(m.recover_orphan(f,f.status())))
        f.command.assert_called_once_with('audio_stream_stop')
    def test_recording_never_stopped(self):
        f=self.fake(self.snapshot(mode='record'))
        with self.assertRaises(RuntimeError): m.recover_orphan(f,f.status())
        f.command.assert_not_called()
    def test_live_client_protected(self):
        f=self.fake(self.snapshot(connected=True))
        with self.assertRaises(RuntimeError): m.recover_orphan(f,f.status(),grace=0)
        f.command.assert_not_called()
    def test_unknown_client_protected(self):
        f=self.fake(self.snapshot(connected=None))
        with self.assertRaises(RuntimeError): m.recover_orphan(f,f.status(),grace=0)
        f.command.assert_not_called()
    def test_disconnecting_client_waited(self):
        from unittest.mock import patch
        f=self.fake(self.snapshot())
        with patch.object(m.time,'sleep'):
            self.assertTrue(m.idle(m.recover_orphan(f,self.snapshot(connected=True))))
    def test_other_session_protected(self):
        f=self.fake(self.snapshot(sid=self.OTHER))
        with self.assertRaises(RuntimeError): m.recover_orphan(f,f.status(),self.SID)
        f.command.assert_not_called()
    def test_unconfirmed_cleanup_refused(self):
        from unittest.mock import patch
        f=self.fake(self.snapshot(),self.snapshot('STOPPED',cleanup=True))
        with patch.object(m.time,'monotonic',side_effect=[0,0,1,10]),patch.object(m.time,'sleep'):
            with self.assertRaises(RuntimeError): m.recover_orphan(f,f.status())
        f.command.assert_called_once_with('audio_stream_stop')
    def test_recovery_disabled(self):
        f=self.fake(self.snapshot())
        with self.assertRaises(RuntimeError): m.prepare_fm(f,103000,recover=False)
        f.command.assert_not_called()
    def test_reconnect_same_session(self):
        f=self.fake(self.snapshot()); self.assertTrue(m.reconnect_ready(f,self.SID,self.snapshot()['digital_audio']))
    def test_reconnect_stopped(self):
        f=self.fake(self.snapshot('STOPPED')); self.assertFalse(m.reconnect_ready(f,self.SID,self.snapshot()['digital_audio']))
    def test_reconnect_missing_service(self):
        f=self.fake(self.snapshot()); f.status.side_effect=m.SnapshotAbsent('missing')
        self.assertFalse(m.reconnect_ready(f,self.SID,self.snapshot()['digital_audio']))
    def test_reconnect_usb_error_then_return(self):
        from unittest.mock import patch
        f=self.fake(self.snapshot()); f.status.side_effect=[m.AdbTransportError('offline'),self.snapshot()]
        with patch.object(m.time,'sleep'):
            self.assertTrue(m.reconnect_ready(f,self.SID,self.snapshot()['digital_audio']))
    def test_reconnect_other_stream_refused(self):
        f=self.fake(self.snapshot(sid=self.OTHER))
        with self.assertRaises(RuntimeError): m.reconnect_ready(f,self.SID,self.snapshot()['digital_audio'])
    def test_socket_eof_classified(self):
        a,b=socket.socketpair();b.close()
        with a,self.assertRaises(m.StreamTransportError): m.read_capture(a)
    def test_corrupt_packet_not_transport(self):
        a,b=socket.socketpair()
        with a,b:
            b.sendall(m.HEADER.pack(0,3))
            with self.assertRaises(ValueError): m.read_capture(a)
    def test_bounded_new_session_attempts(self):
        from unittest.mock import patch
        with patch.object(m,'_capture_once',return_value=(1,self.SID)) as capture,patch.object(m.time,'sleep') as delay:
            self.assertEqual(m.main(["--recovery-attempts","3"]),1); self.assertEqual(capture.call_count,4)
            self.assertEqual([x.args[0] for x in delay.call_args_list],[2,5,10])
            self.assertIsNone(capture.call_args_list[0].args[1]); self.assertEqual(capture.call_args_list[1].args[1],self.SID)
    def test_no_retry_on_normal_exit(self):
        from unittest.mock import patch
        with patch.object(m,'_capture_once',return_value=(0,None)) as capture:
            self.assertEqual(m.main([]),0);capture.assert_called_once()
    def test_cancel_during_backoff(self):
        from unittest.mock import patch
        with patch.object(m,'_capture_once',return_value=(1,self.SID)) as capture,patch.object(m.time,'sleep',side_effect=KeyboardInterrupt):
            self.assertEqual(m.main([]),0);capture.assert_called_once()

if __name__=='__main__': unittest.main(verbosity=2)
