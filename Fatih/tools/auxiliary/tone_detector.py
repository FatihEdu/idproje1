"""Streaming, bounded-memory time signal detector. No third-party dependencies.
Input: FMP1 stereo signed 16-bit little endian 44100 Hz. Left channel only.
A match is an acoustic timing cue, not a verified weather bulletin.
"""
from array import array
from collections import deque
import math
import sys

RATE=44100
BLOCK=1764  # 40 ms
STEP=12
N=BLOCK//STEP
FREQS=(1000.,1022.5,1045.)
COEFF=[([math.cos(2*math.pi*f*i*STEP/RATE) for i in range(N)],
        [math.sin(2*math.pi*f*i*STEP/RATE) for i in range(N)]) for f in FREQS]

class TimeSignalDetector:
    def __init__(self):
        self.reset()
    def reset(self):
        self.buf=bytearray(); self.next=None; self.base=None
        self.on=None; self.end=None; self.scores=[]; self.history=deque(maxlen=6)
    def _block(self, raw):
        a=array('h'); a.frombytes(raw)
        if sys.byteorder!='little': a.byteswap()
        # Average adjacent samples before decimation (simple low-pass).
        x=[sum(a[i:i+2*STEP:2])/STEP for i in range(0,len(a),2*STEP)]
        mean=sum(x)/N; x=[v-mean for v in x]; energy=sum(v*v for v in x)
        if energy/N<25**2: return 0.
        return max(2*(sum(v*c for v,c in zip(x,cs))**2+sum(v*s for v,s in zip(x,ss))**2)/(N*energy) for cs,ss in COEFF)
    def _finish_tone(self):
        start,end=self.on,self.end
        score=sum(self.scores)/len(self.scores)
        self.on=self.end=None; self.scores=[]
        length=(end-start)/RATE
        short=.10<=length<=.34; long=.36<=length<=.72
        if not(short or long): self.history.clear(); return None
        self.history.append((start,end,score,'short' if short else 'long'))
        if len(self.history)!=6: return None
        seq=list(self.history)
        if [p[3] for p in seq]!=['short']*5+['long']: return None
        gaps=[(b[0]-a[0])/RATE for a,b in zip(seq,seq[1:])]
        if not all(.88<=g<=1.12 for g in gaps): return None
        self.history.clear()
        return {'first_frame':seq[0][0], 'end_frame_exclusive':seq[-1][1],
                'tones':[{'first_frame':s,'end_frame_exclusive':e,'duration_seconds':(e-s)/RATE,'coherence':round(q,4)} for s,e,q,_ in seq],
                'start_intervals_seconds':gaps,'frequency_bins_hz':list(FREQS),'block_ms':40}
    def feed(self, first, pcm):
        if len(pcm)%4: raise ValueError('unaligned PCM')
        if self.next!=first: self.reset(); self.base=first
        self.next=first+len(pcm)//4
        self.buf.extend(pcm); matches=[]; pos=0
        while len(self.buf)-pos>=BLOCK*4:
            frame=self.base; self.base+=BLOCK
            q=self._block(self.buf[pos:pos+BLOCK*4]); pos+=BLOCK*4
            if q>=.53:
                if self.on is None: self.on=frame
                self.end=frame+BLOCK; self.scores.append(q)
                # Bound continuous-tone memory. A long tone cannot be a valid cue.
                if len(self.scores)>30: self.scores=self.scores[-30:]
            elif self.on is not None and frame-self.end>=BLOCK:
                match=self._finish_tone()
                if match: matches.append(match)
        if pos: del self.buf[:pos]
        return matches
