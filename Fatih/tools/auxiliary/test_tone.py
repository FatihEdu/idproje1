import array, math, random, tempfile, unittest, json, time
from pathlib import Path
from tone_detector import TimeSignalDetector, RATE
import fm_continuous_capture as m

def pcm(pattern=(.2,.2,.2,.2,.2,.5),freq=1022.5,noise=0):
    rng=random.Random(21); a=array.array('h')
    for i in range(RATE*7):
        t=i/RATE; k=int(t); v=0
        if k<len(pattern) and t-k<pattern[k]:v=round(7000*math.sin(2*math.pi*freq*t))
        v+=rng.randint(-noise,noise); a.extend((v,v))
    return a.tobytes()

class ToneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.good=pcm(noise=1200)
    def test_good(self):
        hits=TimeSignalDetector().feed(0,self.good); self.assertEqual(len(hits),1)
        self.assertEqual(len(hits[0]['tones']),6); self.assertAlmostEqual(hits[0]['end_frame_exclusive']/RATE,5.5,delta=.08)
    def test_packet_splits(self):
        d=TimeSignalDetector();hits=[]
        for i in range(0,len(self.good),8192):hits+=d.feed(900+i//4,self.good[i:i+8192])
        self.assertEqual(len(hits),1); self.assertEqual(hits[0]['first_frame'],900)
    def test_gap_resets(self):
        d=TimeSignalDetector(); i=RATE*3*4
        self.assertEqual(d.feed(0,self.good[:i]),[])
        self.assertEqual(d.feed(i//4+1,self.good[i:]),[])
    def test_manual_reset(self):
        d=TimeSignalDetector(); i=RATE*3*4;d.feed(0,self.good[:i]);d.reset();self.assertEqual(d.feed(i//4,self.good[i:]),[])
    def test_wrong_length(self): self.assertEqual(TimeSignalDetector().feed(0,pcm(pattern=(.2,)*6)),[])
    def test_wrong_frequency(self): self.assertEqual(TimeSignalDetector().feed(0,pcm(freq=800)),[])
    def test_five_tones(self): self.assertEqual(TimeSignalDetector().feed(0,pcm(pattern=(.2,)*5)),[])
    def test_silence(self): self.assertEqual(TimeSignalDetector().feed(0,b'\0'*(RATE*4*7)),[])
    def test_record_integration(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=m.Recorder(Path(tmp),5,20,0,'test',103000,tone=TimeSignalDetector(),bitrate=48)
            wall=time.time_ns();mono=time.monotonic_ns()
            for i in range(0,len(self.good),8192):
                b=self.good[i:i+8192];elapsed=(i+len(b))//4*m.NS//RATE
                r.feed(i//4,b,wall+elapsed,mono+elapsed)
            r.finish('user_stop',True)
            hits=[json.loads(l) for l in (Path(tmp)/'time_signals.jsonl').read_text().splitlines()]
            self.assertEqual(len(hits),1); self.assertEqual(r.total,len(self.good)//4)
            self.assertFalse(hits[0]['bulletin_verified']);self.assertFalse((Path(tmp)/'detected').exists())

if __name__=='__main__':unittest.main()
