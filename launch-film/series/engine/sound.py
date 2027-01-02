# python3 sound.py DAY out.wav [music.wav]    the small sounds of a day, made from nothing: pop, squeak, plop, clack. No song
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
def far(x,d=.55):
    # the same thing, a room away
    n=int(d*SR);ir=R.normal(size=n)*np.exp(-np.arange(n)/SR/(d*.22));ir[0]=6;m=len(x)+n;y=np.fft.irfft(np.fft.rfft(x,m)*np.fft.rfft(ir,m),m);return band(y,110,950)
def mix(*E):
    # several small sounds as one: (when, sound, how loud)
    y=np.zeros(max(int(t*SR)+len(s) for t,s,g in E))
    for t,s,g in E:i=int(t*SR);y[i:i+len(s)]+=s/abs(s).max()*g
    return y
def belt(d,n=15):
    # the belt goes on: a row of little knocks that get faster and slower with it
    E=[]
    for i in range(int(d*n)):
        u=(i+.5)/int(d*n);u=.5-np.sin(np.arcsin(1-2*u)/3);E.append((u*d,tick(.34+.05*(i%3)),.5+.5*np.sin(np.pi*u)))
    return mix(*E)
many=lambda n,spread,k=1.:mix(*[(spread*i/n,clack(k*(.88+.05*((i*5)%7))),1-.05*i) for i in range(n)])
S0=[(.45,whiff(.24),.05),(.72,clack(),.62)]
slap=lambda t,g=.55,k=1.:[(t-.27,whiff(.24),.045),(t,clack(k),g)]
def day2():
    h=lambda i,j:(lambda v:((v^(v>>16))&0xffffffff)/4294967296)(im(v0(i,j)))
    def im(h):return ((h^(h>>13))*1274126177)&0xffffffff
    def v0(a,b):return (a*374761393+b*668265263)&0xffffffff
    E=S0+[(1.22,squeak(.52,300,620,bell(.5,.12)),.075),(1.80,mix((0,pop(.72),1),*[(.012*i,pop(1.1+.07*i),.34) for i in range(9)]),.66)]
    E+=[(1.80+.34+.11*h(i,9),plop(1.9+.08*i),.11) for i in range(9)]+[(2.595+.004*i,tick(.8+.03*i),.07) for i in range(9)]
    run=[(3.16,7,.84),(3.10,8,1.),(3.19,4,.44),(3.13,7,.95),(3.22,9,1.05),(3.11,9,1.15),(3.17,8,.9),(3.10,7,.85),(3.20,6,.72)]
    E+=[(a+T*k/n,plop(2.3+.09*((i*4)%9)),.085*(1-.75*k/n)) for i,(a,n,T) in enumerate(run) for k in range(n)]
    return E+[(4.32,far(plop(.9),.3),.34),(4.62,squeak(.16,430,520,bell(.3,.5)),.050),(5.57,squeak(.22,520,410,bell(.3,.5)),.050)]
def day7(N):
    N=min(60,N);st=min(.04,.44/N);K=min(3,N);E=S0+slap(1.48,.50)+[(1.84+i*st+.34,plop(1.5+.06*(i%9)),.17) for i in range(N)]
    for i,a in enumerate([2.66,3.38,4.10][:K]):E+=[(a+.03,squeak(.13,430+40*i,350+40*i,bell(.3,.5)),.055),(a+.25,pop(1.7+.1*i),.09),(a+.48,plop(1.6+.07*i),.13)]
    return E+[(5.20,pop(1.5),.10)]+[(5.40+i*.145,plop(2.0),.13*(1-.14*i)) for i in range(6)]+slap(6.14,.50)
def eyes():
    # the long one. The same beat as in days.js and music.py
    K=lambda k:1.334+.584*k;E=[(K(-1)-.27,whiff(.24),.05),(K(-1),clack(),.62),(K(0)+.004,pop(),.62),(K(1)+.004,pop(1.14),.62),(K(2),squeak(.17,420,640,bell(.3,.5)),.05),(K(4)+.30,squeak(.72,930,640,bell(.45,.2)),.060)]
    for k,a,b,f in((6.25,6.90,0,760),(7.25,7.90,0,960),(8.15,8.42,0,820),(8.65,8.92,0,1000),(9.3,9.86,0,900)):E.append((K(k),squeak((a-k)*.584,f,f*.72,bell(.4,.2)),.055))
    for k,g in((6,.9),(7,.95),(8,1),(8.5,1),(9,1.05),(10,1.35)):E+=[(K(k)-.05,whiff(.13),.085*g),(K(k)+.01,plop(1.5),.15*g)]
    E+=[(K(12)-.29,whiff(.26),.06),(K(12),clack(.94),.78),(K(12)+.10,squeak(.30,820,600,bell(.3,.15)),.07),(K(12.5)+.02,squeak(.30,900,680,bell(.3,.15)),.06),(K(13),plop(),.56),(K(13)+.178,tick(),.06),(K(13.5),plop(1.16),.54),(K(13.5)+.15,tick(1.15),.05)]
    E+=[(K(14.5),squeak(.26,400,320,bell(.4,.5)),.040),(K(15.12),squeak(.30,330,380,bell(.4,.4)),.045),(K(15.27),plop(1.8),.13),(K(15.75),squeak(.13,420,350,bell(.4,.4)),.045),(K(15.92),plop(2.0),.13),(K(16.6),squeak(.34,340,520,bell(.5,.3)),.045),(K(18.5),squeak(.19,430,720,bell(.3,.45)),.06)]
    return E+[(K(20.35),squeak(.53,1020,560,bell(.5,.12)),.065),(K(21.5),plop(.94),.62),(K(21.5)+.143,tick(.9),.06)]
def metoo():
    # eyes, with the others in it. The same beats as in days.js and music.py
    K=lambda k:1.334+.584*k;E=[]
    # when they blink it is one click, from three places
    for k,g in((-1.5,.20),(1.25,.16),(5.75,.20),(10.25,.34),(18.5,.34)):E+=[(K(k)+.012*i,tick(1.5-.12*i),g*(1-.2*i)) for i in(0,1,2)]
    E+=[(K(-.5),whiff(.12),.035),(K(0)-.05,squeak(.24,420,560,bell(.4,.4)),.045),(K(2)+.004,pop(),.62),(K(3)+.004,pop(1.14),.62),(K(4)-.27,whiff(.24),.05),(K(4),clack(),.66),(K(4.5),squeak(.17,420,640,bell(.3,.5)),.05),(K(6),squeak(.18,520,330,bell(.3,.4)),.06)]
    for a,b,f in((6.4,6.92,760),(7.2,7.92,960),(8.15,8.42,820),(8.62,8.92,980)):E.append((K(a),squeak((b-a)*.584,f,f*.72,bell(.4,.2)),.055))
    for k,g in((7,.95),(8,1),(8.5,1),(9,1.35)):E+=[(K(k)-.05,whiff(.13),.085*g),(K(k)+.01,plop(1.5),.15*g)]
    E+=[(K(10.38),squeak(.26,820,600,bell(.3,.15)),.07),(K(10.75)+.02,squeak(.28,900,680,bell(.3,.15)),.06),(K(11),plop(),.58),(K(11)+.15,tick(),.06),(K(11.5),plop(1.16),.56),(K(11.5)+.14,tick(1.15),.05)]
    E+=[(K(11.95),squeak(.26,400,320,bell(.4,.5)),.042),(K(12.5),squeak(.24,330,390,bell(.4,.4)),.045),(K(12.9),plop(1.8),.13),(K(13.15),squeak(.16,420,350,bell(.4,.4)),.045),(K(13.25),pop(1.5),.10),(K(13.42),pop(1.7),.09),(K(13.95),squeak(.34,340,520,bell(.5,.3)),.05),(K(15),squeak(.19,430,720,bell(.3,.45)),.065)]
    # they look at each other
    E+=[(K(17),whiff(.10),.05),(K(17)+.01,tick(.7),.07),(K(17.5),whiff(.10),.04),(K(17.5)+.01,tick(.8),.06),(K(17.95),whiff(.10),.05),(K(17.95)+.01,tick(.7),.07)]
    E+=[(K(18.5)+.045+.016*i,pop(.84+.10*i),.34) for i in(0,1,2)]
    E+=[(K(19.15),squeak(.44,1020,560,bell(.5,.12)),.065),(K(20.25),plop(.94),.60),(K(20.25)+.14,tick(.9),.06),(K(20.45),whiff(.09),.04)]
    # and theirs, all at once
    return E+[(K(21.02)+.01*i,squeak(.36,880-60*i,500-30*i,bell(.5,.12)),.035) for i in(0,1,2)]+[(K(21.75)+.022*i,plop(.86+.09*i),.42) for i in(0,1,2)]+[(K(21.75)+.16+.03*i,tick(.85+.1*i),.05) for i in(0,1,2)]
def followers():
    import os,json;return json.load(open(os.path.dirname(os.path.abspath(__file__))+'/days/words.json'))['followers']
# a day: how long, its sounds (when, which, how loud), and how loud the loudest is
DAYS={'1':lambda:(7.75,S0+[(1.172,pop(),.60),(1.756,pop(1.14),.60),(2.33,squeak(.17,420,640,bell(.3,.5)),.045),
  (3.205,squeak(.12,760,900,bell(.2,.4)),.075),(3.56,squeak(.50,560,690,bell(.25,.5)),.055),(4.08,squeak(.44,700,980,bell(.3,.25)),.070),
  (4.775,plop(),.52),(4.952,tick(),.06),(4.961,plop(1.16),.50),(5.11,tick(1.15),.05)],.80),
 'eyes':lambda:(15.0,eyes(),.80),
 'metoo':lambda:(15.0,metoo(),.80),
 '2':lambda:(7.5,day2(),.80),
 '3':lambda:(7.9,S0+[(1.30,squeak(1.25,360,250,bell(.3,.5),.05),.035)]+slap(3.28,.50)+[(4.52,squeak(.30,300,420,bell(.5,.4)),.020),(4.97,squeak(.50,330,560,bell(.4,.4)),.040),(5.62,squeak(.36,540,330,bell(.3,.5)),.030),(6.08,squeak(.38,340,640,bell(.4,.2)),.045),(6.50,pop(1.35),.50),(6.53,tick(1.3),.05)],.78),
 '4':lambda:(7.4,S0+[(1.38,squeak(.16,380,430,bell(.3,.4)),.05),(1.62,squeak(2.25,520,930,lambda u:np.minimum(1,u/.12)*np.minimum(1,(1-u)/.10)*(1-.35*u),.05),.20),(5.02,far(mix((0,clack(.55),1),(.17,clack(.8),.55),(.27,plop(.6),.5),(.43,clack(1.1),.22),(.52,clack(1.2),.12))),.30)]+slap(6.08,.60),.80),
 '5':lambda:(7.6,S0+[(1.30,belt(.62),.13),(1.92,clack(.82),.24),(2.06,whiff(.26),.07),(2.315,many(7,.045),.80),(3.60,belt(.62),.13),(4.22,clack(.82),.24),(4.26,whiff(.26),.07),(4.515,many(7,.045,.97),.80),(5.50,squeak(.85,390,300,bell(.3,.5),.05),.060)],.86),
 '6':lambda:(8.0,S0+[(1.32,squeak(.22,330,430,bell(.3,.4)),.06),(1.66,squeak(.46,430,760,bell(.3,.15)),.09),(2.18,mix((0,whiff(.30),1),(.02,squeak(.16,700,1900,bell(.15,.5)),.35)),.34),(3.60,far(mix((0,many(5,.10,.6),1),(.16,clack(.9),.6),(.31,clack(.7),.5),(.40,plop(.55),.5),(.66,clack(1.2),.25),(.80,tick(.7),.15)),.8),.46),(4.75,belt(2.05,11),.11),(6.80,clack(.82),.20),(6.86,plop(.62),.26)],.80),
 '7':lambda:(7.7,day7(followers()),.78),
 '8':lambda:(7.7,S0+slap(1.56)+[(1.77,whiff(.26),.06),(2.04,many(6,.05),.66)]+slap(2.54)+slap(3.66,.42,.93)+slap(4.30,.42,.93)+slap(5.06,.66)+[(5.60,squeak(.20,400,720,bell(.3,.45)),.075)],.82),
 '9':lambda:(6.9,S0+[(1.19,mix((0,tick(.55),1),(.03,clack(1.5),.4)),.20),(1.80,mix((0,clack(.62),1),(.02,tick(.5),.5)),.42),(3.55,squeak(.24,360,450,bell(.4,.5)),.022),(4.62,mix((0,clack(),1),(0,far(clack(),.7),.5)),.60),(5.62,mix((0,tick(.55),1),(.03,clack(1.5),.4)),.24)],.80),
 '10':lambda:(9.9,[(.55,whiff(.50),.030),(1.12,band(clack(.9),60,900),.17),(2.0,belt(1.55,9),.055),(3.55,band(clack(.8),60,900),.10),(4.0,squeak(.14,360,430,bell(.4,.5)),.026),(4.46,squeak(.15,390,350,bell(.4,.5)),.022)],.26)}
if __name__=='__main__':
    L,E,TOP=DAYS[sys.argv[1]]();x=np.zeros(int(L*SR))
    for t,s,g in E:i=int(t*SR);s=s/abs(s).max()*g;n=min(len(s),len(x)-i);x[i:i+n]+=s[:n]
    out=[]
    for c in(0,1):
        # a small dark room, a little different for each ear
        n=int(.32*SR);ir=band(R.normal(size=n),200,4200)*np.exp(-np.arange(n)/SR/.055);ir/=np.sqrt((ir**2).sum());m=len(x)+n;out.append(x+.11*np.fft.irfft(np.fft.rfft(x,m)*np.fft.rfft(ir,m),m)[:len(x)]+.0007*(1 if TOP>.5 else 2)*band(R.normal(size=len(x)),60,900))
    y=np.stack(out,1);y*=TOP/abs(y).max();
    if len(sys.argv)>3:
        # the music stays under what happens
        m=wave.open(sys.argv[3]);m=np.frombuffer(m.readframes(m.getnframes()),'<i2').reshape(-1,2)/32768;m=np.r_[m,np.zeros((max(0,len(y)-len(m)),2))][:len(y)];e=np.sqrt(np.convolve((m**2).mean(1),np.ones(4800)/4800,'same'));y=y*.86+m*(.125/np.percentile(e[e>.01],80));y=np.tanh(y*1.40)*.93;y[-3000:]*=np.linspace(1,0,3000)[:,None]
    y[-240:]*=np.linspace(1,0,240)[:,None];w=wave.open(sys.argv[2],'wb');w.setnchannels(2);w.setsampwidth(2);w.setframerate(SR);w.writeframes((y*32767).astype('<i2').tobytes())
