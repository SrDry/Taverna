"""Reference: unmodified DSP methods from the supplied Taverna.py."""
import threading
import numpy as np

class Engine:
    def __init__(self):
        self.ring=np.zeros(8192,np.float32); self.w=0; self.phase=0.; self.low=0.; self.high=0.; self.delay=np.zeros(4800,np.float32); self.di=0; self.stream=None; self.monitor=None; self.queue=np.zeros(65536,np.float32); self.qw=0; self.qr=0; self.lock=threading.Lock(); self.params=(0,0,0,0,0,0,True,.5,False)
    def process(self,x):
        pitch,bass,treble,grit,comp,verb,listen,volume,bypass=self.params
        if bypass: return x.copy()
        ratio=2**(pitch/12); n=len(x); out=np.empty(n,np.float32)
        # Two overlapping variable-delay read heads, crossfaded to avoid hard resets.
        for i,v in enumerate(x):
            self.ring[self.w]=v
            if abs(pitch)<.01: y=float(v)
            else:
                self.phase=(self.phase+(1-ratio)/1920)%1
                p=self.phase; q=(p+.5)%1
                a=self.w-64-p*1920; b=self.w-64-q*1920
                ia=int(np.floor(a)); ib=int(np.floor(b)); fa=a-ia; fb=b-ib
                ya=self.ring[ia%8192]*(1-fa)+self.ring[(ia+1)%8192]*fa
                yb=self.ring[ib%8192]*(1-fb)+self.ring[(ib+1)%8192]*fb
                wa=np.sin(np.pi*p)**2; y=ya*wa+yb*(1-wa)
            self.w=(self.w+1)%8192
            self.low+=.025*(y-self.low); self.high+=.35*(y-self.high)
            y+=self.low*(10**(bass/20)-1)+(y-self.high)*(10**(treble/20)-1)
            if grit: y=np.tanh(y*(1+grit*.045))/(1+grit*.012)
            if comp: y=np.sign(y)*(min(abs(y),.18)+max(0,abs(y)-.18)/(1+comp*.05))
            d=self.delay[self.di]; self.delay[self.di]=y+d*.28; self.di=(self.di+1)%len(self.delay); out[i]=np.clip(y+d*verb*.005,-.95,.95)
        return out
