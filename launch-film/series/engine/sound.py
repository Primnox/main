# python3 sound.py DAY out.wav    the small sounds of a day, made from nothing: pop, squeak, plop, clack. No song
import sys,wave,numpy as np
SR=48000;R=np.random.default_rng(7);T=lambda d:np.arange(int(d*SR))/SR
def band(x,lo,hi):
    X=np.fft.rfft(x);f=np.fft.rfftfreq(len(x),1/SR);return np.fft.irfft(X/np.sqrt(1+(lo/np.maximum(f,1))**6)/np.sqrt(1+(f/hi)**6),len(x))
ring=lambda t,M:sum(a*np.sin(2*np.pi*f*t+i)*np.exp(-t/d) for i,(f,d,a) in enumerate(M))
def pop(k=1.):
    t=T(.16);f=k*(330+900*(1-np.exp(-t/.020)));return np.sin(2*np.pi*np.cumsum(f)/SR)*np.minimum(1,t/.0012)*np.exp(-t/.021)+.25*band(R.normal(size=len(t)),1500,6000)*np.exp(-t/.0025)
def clack(k=1.):
    # one edge, then the whole card, and the belt under it
    t=T(.30);h=lambda t:ring(t,[(310*k,.026,.55),(735*k,.017,.5),(1460*k,.011,.38),(2650*k,.007,.25)])+.9*band(R.normal(size=len(t)),900,7000)*np.exp(-t/.0055)+.75*np.sin(2*np.pi*88*t)*np.exp(-t/.055)
    a=h(t)*np.minimum(1,t/.0004);n=int(.013*SR);b=.38*a;b[n:]+=a[:-n];return b
def plop(k=1.):
    t=T(.22);f=k*(210+330*(t/.075)**1.3*(t<.075)+330*(t>=.075));return .95*np.sin(2*np.pi*np.cumsum(f)/SR)*np.minimum(1,t/.003)*np.exp(-t/.034)+.30*ring(t,[(560*k,.014,1),(1340*k,.008,.7),(3100*k,.004,.4)])
def tick(k=1.):t=T(.06);return ring(t,[(1900*k,.006,.6),(1100*k,.010,.6)])
def squeak(d,f0,f1,env,rough=.03):
    # skin that holds, lets go, holds: a row of small jerks, not a tone
    t=T(d);u=t/d;j=band(R.normal(size=len(t)),3,35);j/=abs(j).max();f=(f0+(f1-f0)*u)*(1+rough*j);p=np.cumsum(f)/SR;s=2*((p%1)**1.6)-1;s=band(s,500,3600);s+=.8*band(s,f1*1.9,f1*2.6);return s/abs(s).max()*env(u)*(.72+.28*np.sin(2*np.pi*(17*t+1.3*j)))
bell=lambda a,b:lambda u:np.minimum(1,u/a)*np.minimum(1,(1-u)/b)
def whiff(d=.20):t=T(d);return band(R.normal(size=len(t)),500,2600)*np.sin(np.pi*t/d)**2
DAYS={'1':(7.75,[(.45,whiff(.24),.05),(.72,clack(),.62),(1.172,pop(),.60),(1.756,pop(1.14),.60),(2.33,squeak(.17,420,640,bell(.3,.5)),.045),
  (3.205,squeak(.12,760,900,bell(.2,.4)),.075),(3.56,squeak(.50,560,690,bell(.25,.5)),.055),(4.08,squeak(.44,700,980,bell(.3,.25)),.070),
  (4.775,plop(),.52),(4.952,tick(),.06),(4.961,plop(1.16),.50),(5.11,tick(1.15),.05)])}
if __name__=='__main__':
    L,E=DAYS[sys.argv[1]];x=np.zeros(int(L*SR))
    for t,s,g in E:i=int(t*SR);s=s/abs(s).max()*g;n=min(len(s),len(x)-i);x[i:i+n]+=s[:n]
    out=[]
    for c in(0,1):
        # a small dark room, a little different for each ear
        n=int(.32*SR);ir=band(R.normal(size=n),200,4200)*np.exp(-np.arange(n)/SR/.055);ir/=np.sqrt((ir**2).sum());m=len(x)+n;out.append(x+.11*np.fft.irfft(np.fft.rfft(x,m)*np.fft.rfft(ir,m),m)[:len(x)]+.0007*band(R.normal(size=len(x)),60,900))
    y=np.stack(out,1);y*=.80/abs(y).max();y[-240:]*=np.linspace(1,0,240)[:,None];w=wave.open(sys.argv[2],'wb');w.setnchannels(2);w.setsampwidth(2);w.setframerate(SR);w.writeframes((y*32767).astype('<i2').tobytes())
