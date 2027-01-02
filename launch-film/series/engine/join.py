# python3 join.py pictures sound.wav film.mp4 [width]    grades every picture and puts the day together, 24 a second
import sys,os,subprocess,numpy as np
from PIL import Image
from grade import grade
d,snd,o=sys.argv[1:4];F=sorted(f for f in os.listdir(d) if f.endswith('.jpg') and 'part' not in f)
if [int(f[:3]) for f in F]!=list(range(len(F))):sys.exit('a picture is missing')
w,h=Image.open(f'{d}/{F[0]}').size;W=int(sys.argv[4]) if len(sys.argv)>4 else w;H=W*16//9
p=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{w}x{h}','-r','24','-i','-','-i',snd,'-vf',f'scale={W}:{H}:flags=lanczos:out_color_matrix=bt709,format=yuv420p','-c:v','libx264','-preset','slow','-crf','14','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-c:a','aac','-b:a','192k','-movflags','+faststart',o],stdin=subprocess.PIPE)
for f in F:
    m=grade(np.asarray(Image.open(f'{d}/{f}').convert('RGB'),'f4')/255);p.stdin.write((m*255+np.random.default_rng(0).random(m.shape)).clip(0,255).astype('u1').tobytes())
p.stdin.close();sys.exit(p.wait())
