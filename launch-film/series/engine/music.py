# python3 music.py eyes music.wav    the music of a film, played by a small band of recorded instruments (needs: apt install fluidsynth musescore-general-soundfont, pip install mido)
# Time is counted in beats. Beat 0 is the first eye, one beat is .584 s, and days.js counts the same way: what happens in the picture happens on a beat.
import sys,subprocess,tempfile,os,wave,numpy as np,mido
SR=48000;B=.584;T0=1.334;FONT='/usr/share/sounds/sf3/MuseScore_General.sf3';R=np.random.default_rng(3)
N={n:i for i,n in enumerate(['C','Db','D','Eb','E','F','Gb','G','Ab','A','Bb','B'])}
def nr(s):return N[s[:-1]]+12*(int(s[-1])+1)
at=lambda k:T0+B*k
# instrument: program, where it sits (-1 left, 1 right), how loud
BAND={'pizz':(45,-.35,1.0),'bass':(45,.25,1.15),'clar':(71,-.15,.80),'bsn':(70,.30,.95),'tuba':(58,.45,.80),'pic':(72,-.5,.42),'horn':(60,.5,.45),'trb':(57,.15,.50),'perc':(48,.05,.62)}
def eyes():
    E={k:[] for k in BAND};G={k:[] for k in BAND}
    def p(w,k,n,d,v=80):
        for q in(n if isinstance(n,(list,tuple)) else [n]):E[w].append((k,nr(q) if isinstance(q,str) else q,d,v))
    def slide(w,k0,k1,a,b,v=84,up=None):
        # one note that slips away, and is caught again
        p(w,k0,a,k1-k0+(.10 if up else 0),v);G[w].append((k0,k1,b,up))
    def oom(k,lo,ch,v=70):p('tuba',k,lo,.38,v);p('bass',k,lo[:-1]+str(int(lo[-1])+1),.4,v+6);p('pizz',k+.5,ch,.3,v-6);p('horn',k+.5,ch[:2],.2,v-26)
    # before: everybody is the same, one plucked note after the other
    p('bass',-2,'C3',.5,52);p('bass',-1,'C3',.5,62);p('pizz',-.5,'G4',.3,46)
    p('pizz',0,['C5','C4'],.4,84);p('pizz',.5,'G4',.3,50);p('pizz',1,['E5','E4'],.4,90);p('bsn',1.5,'G3',.2,62);p('bsn',1.75,'Bb3',.2,68)
    # proud. A very small parade
    for k,lo,ch in((2,'F2',['A4','C5','F5']),(3,'C2',['A4','C5','F5'])):oom(k,lo,ch)
    for w,o in(('clar',0),('bsn',-24)):
        for k,n,d,v in((2,'C5',.55,92),(2.75,'C5',.2,80),(3,'F5',.42,96),(3.5,'A5',.42,94)):p(w,k,nr(n)+o+(12 if w=='bsn' else 0),d,v-(10 if w=='bsn' else 0))
    p('perc',2,36,.2,58);p('perc',2,38,.2,46);p('perc',2.75,38,.1,34);p('perc',3,38,.1,44);p('perc',3.5,38,.1,38)
    # the first one goes. The tune goes with it
    slide('clar',4,5.88,'C6',-9,96,2);oom(4,'F2',['A4','C5','F5'],64);p('bass',5,'E3',.4,58);p('pizz',5,['Bb4','C5'],.3,50);p('pizz',5.5,['Bb4','C5'],.3,56)
    hit=lambda k,lo,ch,v:(p('pizz',k,ch,.25,v),p('bass',k,lo,.3,v),p('tuba',k,nr(lo)-12,.16,v-14),p('perc',k,38,.1,v-34))
    hit(6,'F3',['A4','C5','F5'],96);slide('bsn',6.12,6.90,'F4',-8,98,2)
    hit(7,'Gb3',['Bb4','Db5','Gb5'],98);slide('clar',7.12,7.90,'Bb5',-8,98,2)
    hit(8,'G3',['B4','D5','G5'],102);slide('bsn',8.06,8.42,'G4',-6,100,2)
    hit(8.5,'Ab3',['C5','Eb5','Ab5'],104);slide('clar',8.56,8.92,'C6',-6,100,2)
    hit(9,'A3',['Db5','E5','A5'],106);slide('clar',9.08,9.86,'E6',-10,100);slide('bsn',9.08,9.86,'A3',10,98)
    for i in range(7):p('pizz',9.125+i*.125,nr('A4')+i,.1,70+5*i);p('perc',9.125+i*.125,38,.06,26+5*i)
    for i in range(8):p('bass',8+i*.25,nr('G2')+i//2,.12,60+3*i)
    # caught. Nobody moves, and nobody plays
    p('pizz',10,['E4','Bb4','C5','E5','C6'],.12,118);p('tuba',10,'C2',.14,104);p('bass',10,'C3',.2,112);p('clar',10,'C6',.12,104);p('bsn',10,'C4',.12,100);p('horn',10,['E4','Bb4'],.12,88);p('perc',10,38,.1,76);p('perc',10,36,.1,74)
    # and there they go
    for i in range(5):p('pizz',12.42+i*.115,nr('B4')-i*2,.1,74-4*i)
    p('bass',13,['Ab2','Ab3'],.5,94);p('bass',13.5,['Db2','Db3'],.6,96);p('tuba',13.5,'Db2',.3,56)
    # it looks for them. On tiptoe
    for k,n in((14,'D3'),(15,'A2'),(16,'D3')):p('bass',k,n,.4,60)
    for k,ch in((14.5,['F4','A4']),(15.5,['E4','A4'])):p('pizz',k,ch,.25,42)
    for k,n,d,v in((14,'A3',.45,70),(14.5,'D4',.40,76),(15,'E4',.20,68),(15.25,'F4',.55,82),(15.87,'E4',.12,64),(16,'D4',.35,74),(16.5,'A3',.25,66)):p('bsn',k,n,d,v)
    # found! Up with them
    for i,n in enumerate(['C4','D4','E4','F4','G4','A4','Bb4','C5']):p('pizz',17+i*.1875,n,.15,58+6*i);p('clar',17+i*.1875,nr(n)+12,.15,46+6*i)
    for i in range(12):p('perc',17.5+i/12,38,.06,20+4*i)
    # prouder than before. The whole band
    for k,lo,ch in((18.5,'F2',['A4','C5','F5']),(19.5,'C2',['A4','C5','F5'])):oom(k,lo,ch,86)
    for w,o,dv in(('clar',0,0),('bsn',-12,-4),('pic',12,-6),('trb',-12,-14)):
        for k,n,d,v in((18.5,'C5',.55,108),(19.25,'C5',.2,96),(19.5,'F5',.42,110),(20,'A5',.42,110)):p(w,k,nr(n)+o,d,v+dv)
    p('perc',18.5,36,.2,84);p('perc',18.5,49,.5,58)
    for k,v in((18.5,66),(19.25,46),(19.5,62),(19.75,44),(20,56),(20.25,48)):p('perc',k,38,.1,v)
    p('tuba',20.5,'F2',.3,78);p('pizz',20.5,['A4','C5','F5'],.25,82);p('bass',20.5,'F3',.3,84)
    # one more goes, all the way down, and the band with it
    slide('clar',20.5,21.34,'C6',-22,102);slide('trb',20.62,21.34,'F4',-16,74)
    # that was that
    p('bass',22,['C2','C3'],.4,92);p('tuba',22,'C2',.22,76);p('pizz',22,['E4','Bb4'],.2,70)
    p('bass',22.5,['F2','F3'],.7,104);p('tuba',22.5,'F1',.30,88);p('pizz',22.5,['F4','A4','C5','F5'],.5,92);p('bsn',22.5,'F3',.16,84);p('perc',22.5,36,.1,56)
    return 15.0,E,G
def metoo():
    """The same little band. The others have a tune too: three short notes, always exactly the same"""
    E={k:[] for k in BAND};G={k:[] for k in BAND}
    def p(w,k,n,d,v=80):
        for q in(n if isinstance(n,(list,tuple)) else [n]):E[w].append((k,nr(q) if isinstance(q,str) else q,d,v))
    def slide(w,k0,k1,a,b,v=84,up=None):p(w,k0,a,k1-k0+(.10 if up else 0),v);G[w].append((k0,k1,b,up))
    def oom(k,lo,ch,v=70):p('tuba',k,lo,.38,v);p('bass',k,lo[:-1]+str(int(lo[-1])+1),.4,v+6);p('pizz',k+.5,ch,.3,v-6);p('horn',k+.5,ch[:2],.2,v-26)
    hit=lambda k,lo,ch,v:(p('pizz',k,ch,.25,v),p('bass',k,lo,.3,v),p('tuba',k,nr(lo)-12,.16,v-14),p('perc',k,38,.1,v-34))
    they=lambda k,v=84,n=('C5','F5','A5'):(p('pic',k,n,.12,v),p('pizz',k,n,.12,v-10))
    # the others. Everything they do is right
    p('bass',-2,'F2',.4,64);they(-1.5);p('bass',-1,'C3',.4,60);p('pizz',-.5,['A4','C5'],.2,62)
    # it looks up at them, and back at itself
    slide('bsn',-.1,.9,'C4',7,86);they(1.25,72);p('bass',1.1,'C3',.3,58);p('bsn',1.5,'G3',.2,62);p('bsn',1.75,'Bb3',.2,68)
    p('pizz',2,['C5','C4'],.4,86);p('pizz',2.5,'G4',.3,52);p('pizz',3,['E5','E4'],.4,92);p('pizz',3.5,['G4','Bb4'],.2,58);p('pizz',3.75,['A4','C5'],.2,64)
    # me too. A very small parade
    hit(4,'C3',['E4','Bb4','C5','E5'],104);p('perc',4,36,.2,70)
    for k,lo,ch in((4.5,'F2',['A4','C5','F5']),):oom(k,lo,ch,76)
    for w,o in(('clar',0),('bsn',-12)):
        for k,n,d,v in((4.5,'C5',.40,96),(5,'F5',.22,96),(5.25,'A5',.35,98)):p(w,k,nr(n)+o,d,v-(8 if w=='bsn' else 0))
    p('perc',4.5,36,.2,58);p('perc',5,38,.1,46);p('perc',5.25,38,.1,40)
    they(5.75);slide('clar',6,6.32,'A5',-7,88);p('bass',6,'E3',.3,70)
    # there they go
    slide('bsn',6.38,6.92,'F4',-8,96,2);hit(7,'F3',['A4','C5','F5'],98)
    slide('clar',7.14,7.92,'Bb5',-8,98,2);hit(8,'G3',['B4','D5','G5'],102)
    slide('bsn',8.06,8.42,'G4',-6,100,2);hit(8.5,'Ab3',['C5','Eb5','Ab5'],104)
    slide('clar',8.56,8.90,'C6',-6,100);slide('bsn',8.56,8.90,'A3',8,98)
    for i in range(8):p('bass',7+i*.25,nr('G2')+i//2,.12,60+3*i)
    for i in range(6):p('pizz',8.25+i*.125,nr('A4')+i,.1,70+5*i);p('perc',8.25+i*.125,38,.06,26+5*i)
    # caught. Nobody moves, and nobody plays
    p('pizz',9,['E4','Bb4','C5','E5','C6'],.12,118);p('tuba',9,'C2',.14,104);p('bass',9,'C3',.2,112);p('clar',9,'C6',.12,104);p('bsn',9,'C4',.12,100);p('horn',9,['E4','Bb4'],.12,88);p('perc',9,38,.1,76);p('perc',9,36,.1,74)
    # they blink
    they(10.25,92)
    for i in range(4):p('pizz',10.5+i*.115,nr('B4')-i*2,.1,74-4*i)
    p('bass',11,['Ab2','Ab3'],.4,96);p('bass',11.5,['Db2','Db3'],.5,98);p('tuba',11.5,'Db2',.3,58)
    # it looks for them. On tiptoe
    for k,n in((12,'D3'),(13,'A2')):p('bass',k,n,.4,62)
    for k,ch in((12.5,['F4','A4']),(13.5,['E4','A4'])):p('pizz',k,ch,.25,44)
    for k,n,d,v in((12,'A3',.40,72),(12.5,'D4',.35,78),(12.87,'E4',.12,66),(13,'F4',.42,84),(13.5,'D4',.3,76)):p('bsn',k,n,d,v)
    # found something
    for i,n in enumerate(['C4','D4','E4','F4','G4','A4','Bb4','C5']):p('pizz',13.95+i*.125,n,.12,60+6*i);p('clar',13.95+i*.125,nr(n)+12,.12,48+6*i)
    for i in range(10):p('perc',14.2+i*.08,38,.05,22+4*i)
    # never was anybody prouder. The whole band
    oom(15,'F2',['A4','C5','F5'],90);oom(16,'C2',['A4','C5','F5'],84)
    for w,o,dv in(('clar',0,0),('bsn',-12,-4),('pic',12,-8),('trb',-12,-12)):
        for k,n,d,v in((15,'C5',.55,110),(15.75,'C5',.2,98),(16,'F5',.42,112),(16.5,'A5',.30,110)):p(w,k,nr(n)+o,d,v+dv)
    p('perc',15,36,.2,86);p('perc',15,49,.5,60)
    for k,v in((15,66),(15.75,46),(16,62),(16.25,44),(16.5,56)):p('perc',k,38,.1,v)
    # they look at each other
    p('bass',17,'B2',.25,62);p('pizz',17,['D5','F5'],.10,58);p('pizz',17.5,['Db5','E5'],.10,54);p('bass',17.95,'C3',.25,66)
    # and now they have them too. Their three notes, a little too low
    they(18.5,104,('B4','E5','Ab5'));p('horn',18.5,['E4','Ab4'],.3,70);p('tuba',18.5,'E2',.16,70)
    # one of its own goes
    slide('clar',19.1,19.95,'C6',-22,102);p('bass',20.25,['C2','C3'],.4,88);p('pizz',20.25,['E4','Bb4'],.2,66)
    # and so do theirs
    for w,n,b in(('pic','A5',-14),('clar','F5',-14),('trb','C4',-14)):slide(w,21,21.55,n,b,96)
    p('bass',21.75,['F2','F3'],.8,108);p('tuba',21.75,'F1',.34,94);p('pizz',21.75,['F4','A4','C5','F5'],.5,96);p('bsn',21.75,'F3',.16,86);p('perc',21.75,36,.1,64)
    return 15.0,E,G
def play(w,ev,gl,L):
    # one instrument by itself, dry
    pr,pan,g=BAND[w];ch=9 if w=='perc' else 0;M=[(0,0,mido.Message('program_change',channel=ch,program=pr)),(0,1,mido.Message('control_change',channel=ch,control=101,value=0)),(0,2,mido.Message('control_change',channel=ch,control=100,value=0)),(0,3,mido.Message('control_change',channel=ch,control=6,value=24)),(0,4,mido.Message('control_change',channel=ch,control=7,value=112))]
    for k,n,d,v in ev:
        t=at(k)+R.normal()*.0035;v=int(np.clip(v+R.normal()*3,1,127));M+=[(t,7,mido.Message('note_on',channel=ch,note=int(n),velocity=v)),(t+d*B,5,mido.Message('note_off',channel=ch,note=int(n)))]
    for a,b,st,up in gl:
        for i in range(49):
            u=i/48;M.append((at(a)+(at(b)-at(a))*u,6,mido.Message('pitchwheel',channel=ch,pitch=int(np.clip(st*u**1.9/24*8192,-8192,8191)))))
        if up is not None:
            for i in range(9):u=i/8;M.append((at(b)+.055*u,6,mido.Message('pitchwheel',channel=ch,pitch=int((st+(up-st)*u)/24*8192))))
        M.append((at(b)+(.062 if up is not None else .05),6,mido.Message('pitchwheel',channel=ch,pitch=0)))
    M.sort(key=lambda m:(m[0],m[1]));f=mido.MidiFile(ticks_per_beat=960);tr=mido.MidiTrack();f.tracks.append(tr);tr.append(mido.MetaMessage('set_tempo',tempo=960000));last=0
    for t,_,m in M:k=int(round(t*1000));m.time=k-last;last=k;tr.append(m)
    tr.append(mido.Message('control_change',channel=ch,control=64,value=0,time=max(0,int(L*1000)+600-last)))
    with tempfile.TemporaryDirectory() as d:
        f.save(d+'/a.mid');subprocess.run(['fluidsynth','-ni','-q','-R','0','-C','0','-g','.6','-r',str(SR),'-F',d+'/a.wav',FONT,d+'/a.mid'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        x=wave.open(d+'/a.wav');y=np.frombuffer(x.readframes(x.getnframes()),'<i2').reshape(-1,2).mean(1)/32768
    y=np.r_[y,np.zeros(max(0,int(L*SR)-len(y)))][:int(L*SR)];return y*g,pan
def room(y,pan,send):
    # a small wooden hall: first the walls, then what is left of them
    n=int(1.1*SR);t=np.arange(n)/SR;o=[]
    for c in(-1,1):
        r=np.random.default_rng(11+c);ir=r.normal(size=n)*np.exp(-t/.17);ir[:int(.012*SR)]=0
        for d,a in((.013+.002*c,.9),(.021,.7),(.029-.003*c,.55),(.041,.4)):ir[int(d*SR)]+=a*14
        X=np.fft.rfft(ir);f=np.fft.rfftfreq(n,1/SR);ir=np.fft.irfft(X/np.sqrt(1+(180/np.maximum(f,1))**4)/np.sqrt(1+(f/3800)**4),n);ir/=np.sqrt((ir**2).sum());m=len(y)+n
        o.append(y*np.sqrt((1+c*pan)/2)*1.2+send*np.fft.irfft(np.fft.rfft(y,m)*np.fft.rfft(ir,m),m)[:len(y)])
    return np.stack(o,1)
FILMS={'eyes':eyes,'metoo':metoo};QUIET={'eyes':[(10.35,12.3),(21.45,21.9)],'metoo':[(9.35,10.2),(17.98,18.45),(20.55,20.95)]}
if __name__=='__main__':
    L,E,G=FILMS[sys.argv[1]]();mix=0;ST={}
    for w in BAND:
        y,pan=play(w,E[w],G[w],L);ST[w]=y;mix=mix+room(y,pan,.30 if w in('bass','tuba','perc') else .42)
    # when it holds its breath the hall does too
    t=np.arange(len(mix))/SR/B-T0/B
    for a,b in QUIET.get(sys.argv[1],[]):mix*=(1-np.clip((t-a)/.55,0,1)*(t<b))[:,None]
    mix/=abs(mix).max()/.9;o=wave.open(sys.argv[2],'wb');o.setnchannels(2);o.setsampwidth(2);o.setframerate(SR);o.writeframes((mix*32767).astype('<i2').tobytes())
    for w,y in ST.items():print(f'{w:5} loudest {abs(y).max():.3f}  while it plays {np.sqrt((y[abs(y)>.002]**2).mean()) if (abs(y)>.002).any() else 0:.3f}')
