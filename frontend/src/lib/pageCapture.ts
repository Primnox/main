/* "Send to chat" in the Code browser: a picture of the page a tab shows.
 *
 * In the desktop app the tab is a native view (lib/nativeBrowser.ts) that the
 * app can't read, so the page draws itself: html2canvas runs inside it and the
 * image comes back through the view's navigation hook (browser.rs,
 * browser_capture). On the web the tab is an iframe of another origin, which
 * no script may read either, so the browser's own tab capture is used: it asks
 * once to share this tab, and the frame's rectangle is cut out of one frame. */
import * as native from './nativeBrowser';

/** The JPEG of a canvas, or of a video frame, cut to at most `max` wide. */
function toJpeg(source: CanvasImageSource, sx: number, sy: number, sw: number, sh: number, max = 1600): Promise<Blob> {
  const k = Math.min(1, max / sw);
  const out = document.createElement('canvas');
  out.width = Math.max(1, Math.round(sw * k));
  out.height = Math.max(1, Math.round(sh * k));
  const g = out.getContext('2d');
  if (!g) return Promise.reject(new Error('This browser cannot draw the picture.'));
  g.fillStyle = '#fff';
  g.fillRect(0, 0, out.width, out.height);
  g.drawImage(source, sx, sy, sw, sh, 0, 0, out.width, out.height);
  return new Promise((resolve, reject) =>
    out.toBlob((b) => (b ? resolve(b) : reject(new Error('The picture came out empty.'))), 'image/jpeg', 0.86),
  );
}

/* What runs in the page: html2canvas (shadowing any AMD or CommonJS loader the
   page has, so it lands on window), then a picture of what is on screen, sent
   back as the fragment of an address the view refuses. */
export function captureScript(id: string, html2canvasSource: string): string {
  return `(function(){
var id=${JSON.stringify(id)};
function send(p){location.href='https://primnox-capture.invalid/#'+id+':'+encodeURIComponent(p);}
try{(function(define,module,exports){${html2canvasSource}
}).call(window);}catch(e){send('error:'+(e&&e.message||e));return;}
var w=innerWidth,h=innerHeight;
window.html2canvas(document.documentElement,{x:scrollX,y:scrollY,width:w,height:h,windowWidth:w,windowHeight:h,scale:Math.min(devicePixelRatio||1,2),useCORS:true,logging:false}).then(function(c){
var k=Math.min(1,1600/c.width),o=document.createElement('canvas');o.width=Math.round(c.width*k);o.height=Math.round(c.height*k);
var g=o.getContext('2d');g.fillStyle='#fff';g.fillRect(0,0,o.width,o.height);g.drawImage(c,0,0,o.width,o.height);
send(o.toDataURL('image/jpeg',0.86));
}).catch(function(e){send('error:'+(e&&e.message||e));});
})();`;
}

/** Read the hand-back fragment: `<id>:<data URL>` or `<id>:error:<message>`. */
export function readCapture(fragment: string, id: string): Blob | Error | null {
  let text: string;
  try {
    text = decodeURIComponent(fragment);
  } catch {
    return null;
  }
  if (!text.startsWith(`${id}:`)) return null;
  const body = text.slice(id.length + 1);
  if (body.startsWith('error:')) return new Error(`The page couldn't draw itself: ${body.slice(6)}`);
  const m = /^data:([^;,]+);base64,(.*)$/s.exec(body);
  if (!m) return new Error('The page sent back something that isn’t a picture.');
  const bytes = Uint8Array.from(atob(m[2]), (c) => c.charCodeAt(0));
  return new Blob([bytes], { type: m[1] });
}

/** A picture of a desktop tab's page. */
export async function captureNative(tab: string, timeoutMs = 20000): Promise<Blob> {
  const id = `c${Date.now().toString(36)}${Math.random().toString(36).slice(2, 7)}`;
  const { default: source } = await import('html2canvas/dist/html2canvas.min.js?raw');
  let off: (() => void) | undefined;
  try {
    return await new Promise<Blob>((resolve, reject) => {
      const timer = window.setTimeout(() => reject(new Error('The page took too long to draw itself.')), timeoutMs);
      void native
        .onCapture((c) => {
          if (c.tab !== tab) return;
          const got = readCapture(c.data, id);
          if (!got) return;
          window.clearTimeout(timer);
          if (got instanceof Error) reject(got);
          else resolve(got);
        })
        .then((u) => {
          off = u;
          return native.capture(tab, captureScript(id, source));
        })
        .catch((e) => {
          window.clearTimeout(timer);
          reject(e instanceof Error ? e : new Error(String(e)));
        });
    });
  } finally {
    off?.();
  }
}

/** A picture of an element of this page, by the browser's tab capture. */
export async function captureRegion(el: Element): Promise<Blob> {
  const media = navigator.mediaDevices;
  if (!media?.getDisplayMedia) throw new Error('This browser can’t take a picture of the page. Use the desktop app, or attach a screenshot.');
  const stream = await media.getDisplayMedia({
    video: { displaySurface: 'browser' },
    audio: false,
    preferCurrentTab: true,
    selfBrowserSurface: 'include',
  } as DisplayMediaStreamOptions);
  try {
    const video = document.createElement('video');
    video.muted = true;
    video.srcObject = stream;
    await video.play();
    await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
    const vw = video.videoWidth;
    const vh = video.videoHeight;
    const surface = stream.getVideoTracks()[0]?.getSettings().displaySurface;
    const kx = vw / window.innerWidth;
    const ky = vh / window.innerHeight;
    /* This tab, at this tab's shape: cut the frame out. Anything else (another
       tab, a window, a screen): keep all of it rather than cut the wrong part. */
    if (surface === 'browser' && Math.abs(kx - ky) < 0.05) {
      const r = el.getBoundingClientRect();
      return await toJpeg(video, r.left * kx, r.top * ky, r.width * kx, r.height * ky);
    }
    return await toJpeg(video, 0, 0, vw, vh);
  } finally {
    stream.getTracks().forEach((t) => t.stop());
  }
}
