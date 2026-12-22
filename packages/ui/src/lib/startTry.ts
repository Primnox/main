/* A page that opens without an error can still be broken: a game whose Start does nothing.
 * Measured 2026-12-22: a snake game set its clock back on every frame, so it drew sixty times a
 * second and never took a step. Nothing threw, so nothing noticed until a person pressed Start.
 *
 * So a second copy of the page, unseen and without sound, is tried once: press Start, watch, press
 * the arrow keys, watch, click in the middle, watch. It is the same sealed page as the visible one
 * (same policy, same sandbox) with an empty storage of its own, so nothing a person did is touched.
 *
 * It speaks only when it is sure. A game that waits for a key moves when it gets one, a timer
 * counts within a second, and anything at all that changes, in the page or on a canvas, is a pass. */

/** Whether there is anything to try: a page that runs by itself, with a word to start it. */
export const mayStart = (html: string): boolean =>
  /<canvas|requestAnimationFrame|setInterval/i.test(html) && /\b(?:start|play|begin|new game)\b/i.test(html) && html.length < 1_500_000;

/** What the person's model is told. */
export const stuckMessage = (name: string, drawing: boolean): string =>
  drawing
    ? `Pressing "${name}" starts nothing: the page keeps drawing, but for several seconds nothing in it moved, not by itself, not after the arrow keys and not after a click. Check how time passes in its loop (a clock set back on every frame never reaches the next step).`
    : `Pressing "${name}" does nothing: nothing on the page changed, not by itself, not after the arrow keys and not after a click.`;

/* Runs first in the page. "Keeps drawing" is counted in strokes on a canvas, not in timers: a memory
 * game with an idle one is only waiting to be played. Frames come from a timer, since a browser may hold back animation frames
 * in a page nobody can see. Focus is refused, or a hidden game would take the message box's. */
export const startTry = `<script>(function(){var W=window,drawn=0,changes=0,later=W.setTimeout.bind(W);
W.requestAnimationFrame=function(f){return later(function(){f(performance.now())},16)};W.cancelAnimationFrame=function(n){clearTimeout(n)};
[W.CanvasRenderingContext2D,W.WebGLRenderingContext,W.WebGL2RenderingContext].forEach(function(c){if(c)['fillRect','clearRect','fill','stroke','drawImage','fillText','putImageData','drawArrays','drawElements'].forEach(function(k){var was=c.prototype[k];if(was)c.prototype[k]=function(){if(this.canvas!==tiny)drawn++;return was.apply(this,arguments)}})});
HTMLElement.prototype.focus=function(){};W.focus=function(){};HTMLMediaElement.prototype.play=function(){return Promise.resolve()};
if(W.AudioNode){var join=AudioNode.prototype.connect;AudioNode.prototype.connect=function(to){return to instanceof AudioDestinationNode?to:join.apply(this,arguments)}}
var get=HTMLCanvasElement.prototype.getContext;HTMLCanvasElement.prototype.getContext=function(k,o){return get.call(this,k,/webgl/.test(k)?Object.assign({},o,{preserveDrawingBuffer:true}):o)};
new MutationObserver(function(l){changes+=l.length}).observe(document,{subtree:true,childList:true,characterData:true,attributes:true});
var STARTS=/^\\W*(?:start|begin|play|new game)\\b(?!.*\\b(?:video|music|song|audio|sound|preview|demo)\\b)/i,ASKS=/\\b(?:tap|click|press|touch)\\b[^.]{0,24}\\bto (?:start|play|begin)\\b/i;
function seen(e){var r=e.getBoundingClientRect(),s=getComputedStyle(e);return r.width*r.height>0&&s.visibility!=='hidden'&&s.opacity!=='0'}
function starter(){var all=document.querySelectorAll('button,[role=button],a,input[type=button],input[type=submit],[onclick]'),i,e;
for(i=0;i<all.length;i++){e=all[i];var t=(e.innerText||e.value||e.getAttribute('aria-label')||'').trim();if(t.length<40&&STARTS.test(t)&&seen(e)&&!e.disabled&&!(e.form&&!e.form.checkValidity()))return{el:e,name:t.split('\\n')[0]}}
all=document.body.querySelectorAll('*');for(i=all.length-1;i>=0;i--){e=all[i];if(e.childElementCount)continue;t=(e.textContent||'').trim();if(t.length<60&&ASKS.test(t)&&seen(e))return{el:e,name:t}}return null}
var tiny=document.createElement('canvas');tiny.width=tiny.height=200;var pen=get.call(tiny,'2d',{willReadFrequently:true});
function picture(){var out='';document.querySelectorAll('canvas').forEach(function(c){if(!c.width||!c.height)return;pen.clearRect(0,0,200,200);try{pen.drawImage(c,0,0,200,200);out+=tiny.toDataURL()+'|'}catch(e){out+=Math.random()}});return out}
/* Something animated by CSS. A fade is over in a moment and says nothing. */
function moving(){return !!document.getAnimations&&document.getAnimations().some(function(a){return a.playState==='running'&&!(W.CSSTransition&&a instanceof CSSTransition)})}
function press(el,x,y){var r=el.getBoundingClientRect(),o={bubbles:true,cancelable:true,composed:true,view:W,clientX:x===undefined?r.left+r.width/2:x,clientY:y===undefined?r.top+r.height/2:y,button:0,pointerId:1,pointerType:'mouse',isPrimary:true};
[['pointerdown',PointerEvent,1],['mousedown',MouseEvent,1],['pointerup',PointerEvent,0],['mouseup',MouseEvent,0]].forEach(function(k){el.dispatchEvent(new k[1](k[0],Object.assign({buttons:k[2]},o)))});
/* Not el.click(): a board asks where. */el.dispatchEvent(new MouseEvent('click',o))}
function key(k,code,n){['keydown','keyup'].forEach(function(t){var e=new KeyboardEvent(t,{key:k,code:code,bubbles:true,cancelable:true});['keyCode','which'].forEach(function(p){Object.defineProperty(e,p,{get:function(){return n}})});(document.activeElement||document.body).dispatchEvent(e)})}
/* Space pauses many games. That the page can say "Paused" is no sign that anything ran. Anywhere in the
 * text: beside a button it reads "PausedStart". */
function paused(){return /paused|resume/i.test(document.body.innerText)}
function tell(m){parent.postMessage({pnxStart:m},'*')}
addEventListener('load',function(){later(function(){var s;try{s=starter()}catch(e){}if(!s)return tell(null);
var before=picture(),first=changes;press(s.el);later(function(){var was=picture(),from=changes,d0=drawn,answered=first!==from||was!==before,n=0,halted=paused();
function look(){if(changes!==from||moving()||picture()!==was){if(halted||n<9||!paused())return tell(null);
key(' ','Space',32);halted=true;n=Math.max(n,10);return later(function(){was=picture();from=changes;later(look,260)},300)}n++;
if(n===5)[['ArrowUp','ArrowUp',38],['ArrowLeft','ArrowLeft',37],['ArrowDown','ArrowDown',40],['ArrowRight','ArrowRight',39]].forEach(function(k,i){later(function(){key(k[0],k[1],k[2])},i*130)});
if(n===9)key(' ','Space',32);
if(n===11)key('Enter','Enter',13);
if(n===13){var c=document.querySelector('canvas')||document.body,r=c.getBoundingClientRect();/* Near and far: a board answers only where there is a piece. */[[.5,.4],[.2,.2],[.8,.7],[.5,.93],[.06,.93],[.44,.8]].forEach(function(at,i){later(function(){press(c,r.left+r.width*at[0],r.top+r.height*at[1])},i*90)})}
if(n<18)return later(look,260);
var drawing=drawn-d0>40;if(drawing||!answered)tell({name:s.name.slice(0,40),drawing:drawing});else tell(null)}
later(look,260)},350)},500)});})();</script>`;
