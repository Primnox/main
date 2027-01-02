# python3 words.py [followers]    writes the words of the ten days onto the lettering picture days/atlas.png
# The film's own lines in fields 1 to 48 aren't used by the days, so the days have them. 49, 50 and 87 to 92 stay as they were.
import sys,os,json
from PIL import Image,ImageDraw,ImageFont
Image.MAX_IMAGE_PIXELS=None;HERE=os.path.dirname(os.path.abspath(__file__));N=int(sys.argv[1]) if len(sys.argv)>1 else 11
def font(z):f=ImageFont.truetype(HERE+'/dm.ttf',z);f.set_variation_by_axes([14,700]);return f
def width(f,s,ls):return sum(f.getlength(s[:i+1])-f.getlength(s[:i]) for i in range(len(s)))+ls*(len(s)-1)
def line(g,x,y,s,z,ls):
    # every letter at its place with the pairs kept, a little closer than the font has it
    f=font(z)
    for i,c in enumerate(s):g.text((x+f.getlength(s[:i+1])-f.getlength(c)+i*ls*z,y),c,font=f,fill=255,anchor='ls')
def field(L,sizes,lead=.97,x=62,up=0):
    im=Image.new('L',(960,540));g=ImageDraw.Draw(im);k=min([1]+[824/width(font(z),s,-.042*z) for s,z in zip(L,sizes)]);Z=[round(z*k) for z in sizes];cap=.70;h=cap*Z[0]+sum(lead*z for z in Z[1:]);y=(540-h)/2+cap*Z[0]+4-up
    for i,(s,z) in enumerate(zip(L,Z)):
        if i:y+=lead*z
        line(g,x,y,s,z,-.042)
    return im
def without(im,boxes):
    # letters that somebody took
    im=im.copy();g=ImageDraw.Draw(im)
    for b in boxes:g.rectangle(b,fill=0)
    return im
ai=lambda *L,z=160:field(L,[z]*len(L))
day=lambda n,w:field([f'day {n}:',*w.split('|')],[154]+[214]+[] if '|' not in w else [126,172,172],.93)
me=lambda *L,z=172:field(L,[z]*len(L),1.0)
W={ # what the others say                     their answers
 'agents':ai('Now with','agents.'),'thinking':ai('It is','thinking.'),'still':ai('It is still','thinking.'),'slides':ai('It does','slides now.'),'next':ai('Next','slide.',z=200),
 'happy':ai('Happy','to help!',z=150),'right':ai('You\u2019re','absolutely','right!',z=122),'fast':ai('10x','faster.',z=190),'loved':ai('Loved by','millions.'),
 'best':ai('Best AI:','me.',z=140),'also':ai('Best AI:','also me.',z=140),'stillme':ai('Best AI:','still me.',z=140),'launch':ai('The biggest','launch ever.',z=150),
 'd4':day(4,'slides.'),'d5':day(5,'being|helpful.'),'d6':day(6,'being 10x|faster.'),'d7':day(7,'followers.'),'d8':day(8,'winning.'),'d9':day(9,'a big|launch.'),'d10':day(10,'nothing.'),
 'many':ai(str(N),'followers.' if N!=1 else 'follower.',z=200),'less':ai(str(N-1),'followers.' if N-1!=1 else 'follower.',z=200),'part':ai('took part.',z=200),
 # people. Small letters, no full stop, typed in bed
 'is5':me('is 2 + 2 = 5',z=190),'is6':me('so is it 6',z=200),'sleep':me('cant sleep',z=200),
 'blink':ai('Now','they','blink.',z=134),
 # the long one with the others in it. The drop takes the two round letters for its eyes (days.js knows where they lie)
 'too':field(['Me too.'],[235],up=92)}
W['met']=without(W['too'],[(530,0,798,540)])
KEEP={'eyes':87,'d1':90,'d2':91,'d3':92,'blank':95}
if __name__=='__main__':
    if N<1:sys.exit('day 7 needs at least one follower, or nobody can leave')
    p=HERE+'/days/atlas.png';A=Image.open(p).convert('RGB');M=dict(KEEP)
    for i,(k,im) in enumerate(W.items()):M[k]=i+1;A.paste(Image.merge('RGB',[im]*3),(((i+1)%8)*960,((i+1)//8)*540))
    A.save(p,optimize=True);json.dump({'followers':N,**M},open(HERE+'/days/words.json','w'),indent=1)
