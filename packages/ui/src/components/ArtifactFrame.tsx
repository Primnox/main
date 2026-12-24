import { useEffect, useImperativeHandle, useLayoutEffect, useMemo, useRef, type Ref } from 'react';
import { stripArtifactLibTags, useArtifactLibScripts } from './artifactLibs';

/** The sandbox every model-written page runs in, small pictures of one included.
 *  `allow-scripts`, because a page without JavaScript has no transitions and no
 *  keys. Never add allow-same-origin to it: the two together put the page in its
 *  own document's origin, from where it can take the sandbox off itself. */
export const PREVIEW_SANDBOX = 'allow-scripts';

/* A model-written page, run with no way out.
 *
 * It is written by a model, may be edited by the user's next sentence, and is
 * meant to work offline. So it is handed to the frame as srcDoc with a
 * Content-Security-Policy of its own, which means three independent locks:
 *
 *   1. sandbox="allow-scripts" and never allow-same-origin (see PREVIEW_SANDBOX):
 *      the page is an opaque origin, with no cookies, storage or parent DOM.
 *   2. The CSP below: no request of any kind leaves the frame. connect-src and
 *      every other fetch directive that could carry data out is 'none', so
 *      fetch, XHR, WebSocket, beacons, remote images, fonts, stylesheets,
 *      scripts, iframes and form posts all fail. Only data: and blob: URLs,
 *      and the page's own inline code, work. That is also what makes the
 *      artifact behave the same with the network unplugged.
 *   3. No allow-popups, allow-top-navigation, allow-forms or allow-modals, so
 *      the page cannot open a window, take over the tab or submit anywhere.
 *
 * A CSP has two gaps, both measured in Chromium (2026-12-22) with a page that
 * sent a secret to a listener, and both closed elsewhere:
 *
 *   - It doesn't govern the frame going somewhere itself (location.href, a meta
 *     refresh). Only the page that holds the frame can say where a frame may go:
 *     frame-src in frontend/index.html.
 *     The browser may still open a connection to the host before it is refused, sending nothing.
 *   - It doesn't govern WebRTC. NO_WAY_OUT below takes that away.
 *   - It doesn't govern <link rel="prerender">, which fetched the address whole. NO_LINKS below.
 */
export const ARTIFACT_CSP = [
  "default-src 'none'",
  "script-src 'unsafe-inline' 'unsafe-eval'",
  "style-src 'unsafe-inline'",
  'img-src data: blob:',
  'font-src data:',
  'media-src data: blob:',
  "connect-src 'none'",
  "frame-src 'none'",
  "object-src 'none'",
  "form-action 'none'",
  "base-uri 'none'",
  // Every string that becomes markup goes past NO_LINKS below first.
  "require-trusted-types-for 'script'",
  'trusted-types default',
].join('; ');

const META = `<meta http-equiv="Content-Security-Policy" content="${ARTIFACT_CSP}">`;

/* An opaque origin has no storage, and merely touching `localStorage` throws.
 * Models save to it constantly, so the first line that did took the whole script
 * down and the page's buttons did nothing. Give it one that lasts as long as the
 * page: nothing reaches the app's own storage. */
const STORAGE_SHIM = `<script>['localStorage','sessionStorage'].forEach(function(n){try{window[n].length;return}catch(e){}
var m=new Map(),s={getItem:function(k){k=String(k);return m.has(k)?m.get(k):null},setItem:function(k,v){m.set(String(k),String(v))},
removeItem:function(k){m.delete(String(k))},clear:function(){m.clear()},key:function(i){var a=Array.from(m.keys());return i<a.length?a[i]:null},
get length(){return m.size}};Object.defineProperty(window,n,{value:s,configurable:true})});</script>`;
/* Downloads. The sandbox has no allow-downloads (a page must not drop files on
 * the person's disk by itself), so a page's own "Download CSV" or "Save image"
 * did nothing at all. This hands the file to the app instead, which saves it
 * and says so. Only right after the person clicked or typed in the page
 * (navigator.userActivation), so nothing downloads on its own. Covers both
 * ways pages do it: an <a download> clicked, or one made and .click()ed in a
 * script, with a blob: URL (made here, so its Blob is remembered) or a data: URL. */
const DOWNLOAD_SHIM = `<script>(function(){var blobs=new Map(),make=URL.createObjectURL;
URL.createObjectURL=function(o){var u=make.call(URL,o);if(o instanceof Blob)blobs.set(u,o);return u};
function active(){return !navigator.userActivation||navigator.userActivation.isActive}
function named(a){var n=a.getAttribute('download')||'';if(!n){try{n=decodeURIComponent((a.href.split('/').pop()||'').split('?')[0])}catch(e){}}return n||'download'}
function fromData(h){var i=h.indexOf(','),meta=h.slice(5,i),body=h.slice(i+1),bytes;
if(/;base64/i.test(meta)){var bin=atob(body);bytes=new Uint8Array(bin.length);for(var j=0;j<bin.length;j++)bytes[j]=bin.charCodeAt(j)}
else bytes=new TextEncoder().encode(decodeURIComponent(body));return new Blob([bytes],{type:meta.split(';')[0]||'application/octet-stream'})}
function send(a){if(!active())return false;var h=a.href||'',b=blobs.get(h);
try{if(!b&&/^data:/i.test(h))b=fromData(h)}catch(e){return false}
if(!b)return false;parent.postMessage({pnxDownload:b,name:named(a)},'*');return true}
document.addEventListener('click',function(e){var a=e.target&&e.target.closest&&e.target.closest('a[download]');if(a&&send(a))e.preventDefault()},true);
var click=HTMLAnchorElement.prototype.click;HTMLAnchorElement.prototype.click=function(){if(this.hasAttribute('download')&&send(this))return;return click.call(this)};
})();</script>`;

/* Saved data. localStorage in a page the app can keep: `stored` is what the
 * page saved last time, put back before any of its code runs, and every change
 * is posted to the app to keep (ArtifactFrame's `storage`). Installed before
 * STORAGE_SHIM, which then leaves localStorage alone; sessionStorage stays
 * in-memory, as its name says. */
function persistentShim(stored: Record<string, string>): string {
  const json = JSON.stringify(stored).replace(/</g, '\\u003c').replace(/\u2028/g, '\\u2028').replace(/\u2029/g, '\\u2029');
  return `<script>(function(){var m=new Map(Object.entries(${json}));
function tell(){parent.postMessage({pnxStorage:Object.fromEntries(m)},'*')}
var s={getItem:function(k){k=String(k);return m.has(k)?m.get(k):null},
setItem:function(k,v){m.set(String(k),String(v));tell()},removeItem:function(k){if(m.delete(String(k)))tell()},
clear:function(){if(m.size){m.clear();tell()}},key:function(i){var a=Array.from(m.keys());return i<a.length?a[i]:null},
get length(){return m.size}};Object.defineProperty(window,'localStorage',{value:s,configurable:true})})();</script>`;
}

/* A way back out by keyboard. Focus inside the page stays there: the app's own
 * Escape never sees the key, so a keyboard user was trapped (the report lists
 * this as a known limitation of Claude's older artifacts). On window, after the
 * page's own handlers: a page that uses Escape itself (closing its own dialog)
 * calls preventDefault, and the app leaves it alone. */
const ESCAPE_SHIM = `<script>window.addEventListener('keydown',function(e){if(e.key==='Escape'&&!e.defaultPrevented)parent.postMessage({pnxEscape:true},'*')});</script>`;
/* What no CSP directive covers. WebRTC sends packets to any address the page names (connect-src
 * doesn't apply and Chromium has no `webrtc` directive), so it is removed. A frame inside the page
 * would bring a fresh copy of it, and `frame-src 'none'` stops neither srcdoc nor javascript:
 * frames, so frames are taken out as they appear: a MutationObserver runs before the frame's own
 * document can. Shadow trees are watched as they are made; the ways to make one from markup, which
 * nothing can watch, are off (withArtifactCsp drops the attribute). The natives it uses are kept
 * first and called through Reflect.apply, so the page can't swap them. */
const NO_WAY_OUT = `<script>(function(){['RTCPeerConnection','webkitRTCPeerConnection','RTCDataChannel','RTCIceTransport'].forEach(function(n){try{delete window[n]}catch(e){}});
var apply=Reflect.apply,remove=Element.prototype.remove,MO=MutationObserver,observe=MO.prototype.observe,
inDoc=Document.prototype.querySelectorAll,inTree=DocumentFragment.prototype.querySelectorAll,shadow=Element.prototype.attachShadow;
function watch(root,all){function sweep(){var l=apply(all,root,['iframe,frame,object,embed,fencedframe,portal']);for(var i=0;l[i];i++)apply(remove,l[i],[])}
apply(observe,new MO(sweep),[root,{childList:true,subtree:true}]);sweep()}
watch(document,inDoc);
Element.prototype.attachShadow=function(o){var r=apply(shadow,this,[o]);watch(r,inTree);return r};
[[Element.prototype,'setHTMLUnsafe'],[ShadowRoot.prototype,'setHTMLUnsafe'],[Document,'parseHTMLUnsafe']].forEach(function(p){try{delete p[0][p[1]]}catch(e){}})})();</script>`;
/* <link rel="prerender" href="https://…?secret"> is fetched whatever the policy says (Chromium,
 * 2026-12-22), the moment it is in the page, so taking it out afterwards is too late. No link can
 * load anything here in any case, so none is made. Markup has its <link> tags turned into
 * <bgsound>, the one empty, dead element that may stand in a head: the page's own source by
 * withArtifactCsp, and what its scripts write by the Trusted Types policy, which the browser asks
 * about every such string. document.write takes a tag in pieces, so a piece that may be one is held
 * until the rest comes. The calls that make an element by name make the dead one too, and it
 * reports the error a refused link does. Of XML only links in the HTML namespace are touched, as
 * those could be moved into the page: a feed's own <link> is just a word.
 *
 * The page's scripts share these built-ins and may swap any of them (a RegExp whose exec finds
 * nothing, a setter on Array.prototype), so the natives are kept first, letters are compared by hand,
 * and nothing is put in a list or read past the end of a string. Each was tried in Chromium. */
const LINK_TAG = /<(\/?)link(?=[\s\/>])/gi;
const NO_LINKS = `<script>(function(){var apply=Reflect.apply,XH='http://www.w3.org/1999/xhtml',xml=false,held='',D=Document.prototype,S=String.prototype,
slice=S.slice,find=S.indexOf,last=S.lastIndexOf,make=D.createElement,makeNS=D.createElementNS,write=D.write,byNS=D.getElementsByTagNameNS,all=DocumentFragment.prototype.querySelectorAll,swap=Element.prototype.replaceWith,
content=Object.getOwnPropertyDescriptor(HTMLTemplateElement.prototype,'content').get,send=EventTarget.prototype.dispatchEvent,Str=String,Ev=Event,later=setTimeout,win=window,low='link',up='LINK',ends=' \\t\\n\\f\\r/>';
function word(s,at){for(var i=0;i<4;i++)if(s[at+i]!==low[i]&&s[at+i]!==up[i])return false;return true}
function named(n){return n.length===4&&word(n,0)}
function dead(){var e=apply(make,document,['bgsound']);apply(later,win,[function(){apply(send,e,[new Ev('error')])},0]);return e}
function clean(s){var out='',at=0,i=-1,j;while((i=apply(find,s,['<',i+1]))>=0){j=s[i+1]==='/'?i+2:i+1;
if(word(s,j)&&(s[j+4]===undefined||apply(find,ends,[s[j+4]])>=0)){out+=apply(slice,s,[at,j])+'bgsound';at=j+4}}return at?out+apply(slice,s,[at]):s}
function part(s){var i=apply(last,s,['<']),j,k;if(i<0)return s.length;j=i+1<s.length&&s[i+1]==='/'?i+2:i+1;for(k=0;k<4&&j+k<s.length;k++)if(s[j+k]!==low[k]&&s[j+k]!==up[k])return s.length;return j+k===s.length?i:s.length}
function put(doc,a,end){var s=held,i,n;for(i=0;i<a.length;i++)s+=Str(a[i]);s+=end;n=part(s);held=apply(slice,s,[n]);apply(write,doc,[clean(apply(slice,s,[0,n]))])}
D.write=function(){put(this,arguments,'')};D.writeln=function(){put(this,arguments,'\\n')};
D.createElement=function(n,o){n=Str(n);return named(n)?dead():apply(make,this,arguments.length>1?[n,o]:[n])};
D.createElementNS=function(ns,n,o){n=Str(n);if(ns!==null)ns=Str(ns);return ns===XH&&named(apply(slice,n,[apply(find,n,[':'])+1]))?dead():apply(makeNS,this,arguments.length>2?[ns,n,o]:[ns,n])};
function clear(links,holders,live){var i=0,e,f;while(e=links[i]){apply(swap,e,[dead()]);if(!live)i++}for(i=0;e=holders[i];i++){f=apply(content,e,[]);clear(apply(all,f,['link']),apply(all,f,['template']))}}
var parse=DOMParser.prototype.parseFromString;DOMParser.prototype.parseFromString=function(s,type){s=Str(s);type=Str(type);xml=type!=='text/html';
try{var d=apply(parse,this,[s,type])}finally{xml=false}clear(apply(byNS,d,[XH,'link']),apply(byNS,d,[XH,'template']),true);return d};
var define=CustomElementRegistry.prototype.define;CustomElementRegistry.prototype.define=function(n,c,o){var x=o&&o.extends;if(x===undefined||x===null)return apply(define,this,[n,c]);
x=Str(x);if(named(x))throw new TypeError('A link cannot be extended here.');return apply(define,this,[n,c,{extends:x}])};
try{delete window.XSLTProcessor}catch(e){}
if(window.trustedTypes){trustedTypes.createPolicy('default',{createHTML:function(s){return xml?s:clean(s)},createScript:function(s){return s},createScriptURL:function(s){return s}});
/* A library that finds trustedTypes makes a policy of its own, which the page's rules refuse. */try{delete window.trustedTypes}catch(e){}}})();</script>`;
const MAX_DOWNLOAD_BYTES = 50 * 1024 * 1024;
/* Looking a name up is a message too, and no CSP directive covers it. Once off, a page can't turn it on. */
const NO_LOOKUPS = '<meta http-equiv="x-dns-prefetch-control" content="off">';
const SHIMS = NO_LOOKUPS + STORAGE_SHIM + DOWNLOAD_SHIM + ESCAPE_SHIM + NO_WAY_OUT + NO_LINKS;

/* `allow-forms` on top of the preview sandbox. Without it the browser never
 * fires `submit`, so every "type and press Add" page was dead. Nothing can be
 * sent anywhere: the policy above says form-action 'none'. */
export const ARTIFACT_SANDBOX = `${PREVIEW_SANDBOX} allow-forms`;

/** The page with the CSP as the very first thing in it. A meta policy only
 *  governs what comes after it, so it goes before everything the model wrote:
 *  nothing here looks for the page's own `<head>`. It used to, and the first
 *  `<head` in the text could be inside a comment (the policy landed there and
 *  did nothing) or come after a script that had already run. The parser folds
 *  the page's own `<html>` and `<head>` tags into the ones opened here, their
 *  attributes included; only its doctype is repeated in front, so that a page
 *  in standards mode stays in it. Existing
 *  `<base>` tags are dropped: a base could point relative URLs anywhere, and
 *  `base-uri 'none'` only stops a base the CSP can see being SET.
 *
 *  `libs` is the inline text of the bundled libraries the page asked for (see
 *  artifactLibs). It goes right after the policy and the storage shim, so it
 *  is still governed by the CSP and is ready before the page's own scripts. The
 *  CDN tags it replaces are removed from the page. */
export function withArtifactCsp(html: string, libs = '', stored?: Record<string, string> | null): string {
  const source = stripArtifactLibTags(
    html.replace(/^\uFEFF/, '').replace(/<base\b[^>]*>/gi, '').replace(/\bshadowrootmode\b/gi, 'pnxshadowmode').replace(LINK_TAG, '<$1bgsound'),
  );
  const doctype = /^\s*(?:<!--[\s\S]*?-->\s*)*(<!doctype[^>]*>)/i.exec(source)?.[1] ?? '';
  return `${doctype}<head>${META}${stored ? persistentShim(stored) : ''}${SHIMS}${libs}${source}`;
}

/** An SVG as an image URL. Shown through <img>, a browser runs no script in it
 *  and fetches nothing it references, which is safer than sanitising markup
 *  and then injecting it into the page. */
export function svgDataUrl(svg: string): string {
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
}

/* Reports the page's own runtime errors to the app, so the panel can say what
 * broke and offer to fix it. It is the first script in the page, so it is
 * listening before the model's code runs. It only posts to the parent window,
 * which stays inside the machine: the CSP still blocks every request. */
/* `pnxEarly` says nobody had touched the page yet: it broke by itself, on opening. A page that
 * throws nothing but draws nothing (a script that stopped, a root never filled) is told of too:
 * to the person it is a blank sheet. */
const ERROR_PROBE = `<script>(function(){var n=0,ours=0/*pnx-lines*/;
function s(m){if(/^ResizeObserver loop/.test(m))return;if(/^Script error/.test(m))m='A script on the page stopped with an error. This browser does not say which.';if(n++<5)try{parent.postMessage({pnxArtifactError:String(m).slice(0,600),pnxEarly:!(navigator.userActivation&&navigator.userActivation.hasBeenActive)},'*')}catch(e){}}
addEventListener('error',function(e){if(e.message)s(e.message+(e.lineno>ours?' (line '+(e.lineno-ours)+')':''))});
addEventListener('unhandledrejection',function(e){var r=e.reason;s('Unhandled promise rejection: '+(r&&r.message||r))});
addEventListener('load',function(){setTimeout(function(){if(n||!document.body||!innerWidth||document.visibilityState==='hidden')return;
var all=document.body.querySelectorAll('*');for(var i=0;i<all.length;i++){var r=all[i].getBoundingClientRect();if(r.width*r.height>0)return}
if(!document.body.innerText.trim()&&getComputedStyle(document.body).backgroundImage==='none')s('The page opened but shows nothing.')},2500)});})();</script>`;

/** withArtifactCsp, plus the error probe straight after the policy. */
export function withErrorProbe(doc: string): string {
  const at = doc.indexOf(META);
  return at < 0 ? doc : doc.slice(0, at + META.length) + ERROR_PROBE + doc.slice(at + META.length);
}

/* Pointing: while the app says so, the page outlines whatever is under the pointer and a
 * click reports that element instead of doing what it would normally do. It answers only its
 * own parent, and describes only the element: tag, a little text, a short path, the opening of
 * its HTML and how it looks now. `e` is its number in the page's source (the app's
 * elementEdit.ts); what a script drew has none.
 *
 * The app can then change that element here while the person tries things (`pnxEdit`), so
 * nothing restarts; what is saved is the source, changed the same way by the app. */
const PICKER = `<script>(function(){var on=false,hover=null,sel=null;
var css=document.createElement('style');css.textContent='[data-pnx-hover]{outline:2px solid rgba(91,100,201,.75)!important;outline-offset:1px!important}[data-pnx-on]{outline:3px solid #8e95e1!important;outline-offset:2px!important}';
function mark(el,name,was){if(was)was.removeAttribute(name);if(el){if(!css.isConnected)(document.head||document.documentElement).appendChild(css);el.setAttribute(name,'')}return el}
function path(el){var p=[];while(el&&el.nodeType===1&&p.length<4){var s=el.tagName.toLowerCase();if(el.id){p.unshift(s+'#'+el.id);break}var c=(el.getAttribute('class')||'').trim().split(/\\s+/)[0];if(c)s+='.'+c;p.unshift(s);el=el.parentElement}return p.join(' > ')}
function num(el){var v=el.getAttribute('data-pnx-e');return v===null?null:Number(v)}
function find(e){return typeof e==='number'?document.querySelector('[data-pnx-e="'+e+'"]'):null}
function pick(t){if(!t||t===document.documentElement)t=document.body;sel=mark(t,'data-pnx-on',sel);hover=mark(null,'data-pnx-hover',hover);
var c=getComputedStyle(t);
try{parent.postMessage({pnxPicked:{tag:t.tagName.toLowerCase(),text:String(t.innerText||t.alt||t.value||'').trim().slice(0,160),
outer:t.outerHTML.replace(/ data-pnx-(?:e|on|hover)="\\d*"/g,'').slice(0,500),path:path(t),e:num(t),up:!!t.parentElement&&t!==document.body,
look:{color:c.color,background:c.backgroundColor,size:parseFloat(c.fontSize)||16,weight:parseInt(c.fontWeight)||400,align:c.textAlign}}},'*')}catch(x){}}
addEventListener('message',function(m){if(m.source!==parent)return;var d=m.data;if(!d)return;
if(typeof d.pnxPick==='boolean'){on=d.pnxPick;if(!on)hover=mark(null,'data-pnx-hover',hover);document.documentElement.style.cursor=on?'crosshair':''}
if('pnxSelect' in d){if(d.pnxSelect===null)sel=mark(null,'data-pnx-on',sel);else if(!sel||num(sel)!==d.pnxSelect){var f=find(d.pnxSelect);if(f)pick(f)}}
if(d.pnxUp===true&&sel&&sel.parentElement)pick(sel.parentElement);
var c=d.pnxEdit;if(!c)return;var el=find(c.e);if(!el)return;
if(c.style)for(var k in c.style){if(c.style[k]===null)el.style.removeProperty(k);else el.style.setProperty(k,String(c.style[k]))}
if(typeof c.text==='string')el.textContent=c.text;
if(c.remove){if(sel===el)sel=null;el.remove()}
if(c.move===1||c.move===-1){var o=el;do{o=c.move>0?o.nextElementSibling:o.previousElementSibling}while(o&&num(o)===null);if(o){o.parentNode.insertBefore(el,c.move>0?o.nextSibling:o);el.scrollIntoView({block:'nearest'})}}});
/* Not for a finger: a page that changes as it is touched keeps the tap to itself. */document.addEventListener('pointerover',function(e){if(on&&e.pointerType==='mouse'&&e.target.nodeType===1)hover=mark(e.target===sel?null:e.target,'data-pnx-hover',hover)},true);
['mousedown','mouseup','pointerdown','pointerup','touchstart','touchend','submit','dblclick','contextmenu'].forEach(function(n){document.addEventListener(n,function(e){if(on){if(e.cancelable&&n.indexOf('touch')<0)e.preventDefault();e.stopPropagation()}},{capture:true,passive:false})});
document.addEventListener('click',function(e){if(!on)return;e.preventDefault();e.stopPropagation();pick(e.target)},true);
document.addEventListener('keydown',function(e){if(on&&e.key==='Escape'){e.preventDefault();on=false;hover=mark(null,'data-pnx-hover',hover);sel=mark(null,'data-pnx-on',sel);document.documentElement.style.cursor='';try{parent.postMessage({pnxPickCancel:true},'*')}catch(x){}}},true);
})();</script>`;

/** Lines are told as they are in the page's own source. What is put in front of it is fifty
 *  lines or so, and more with a library: "line 54" of a page with one sent the fix looking in
 *  the wrong place. */
export function countFromPage(doc: string, html: string): string {
  const lines = (t: string) => t.split('\n').length;
  return doc.replace('ours=0/*pnx-lines*/', `ours=${Math.max(0, lines(doc) - lines(html))}`);
}

/** The picker straight after the policy (and the error probe, when there is one). */
export function withPicker(doc: string): string {
  const at = doc.indexOf(META);
  return at < 0 ? doc : doc.slice(0, at + META.length) + PICKER + doc.slice(at + META.length);
}

/* Tweaks: the app sends new text for the page's own numbered <style> blocks, and the page
 * changes without starting again. Only its own parent is heard, and only text goes into
 * styles that are there already (plus one of ours), under the same policy as the rest. */
const RESTYLE = `<script>addEventListener('message',function(e){if(e.source!==parent)return;var d=e.data&&e.data.pnxStyle;if(!d||!Array.isArray(d.texts))return;
d.texts.forEach(function(t,i){var s=document.querySelector('style[data-pnx-s="'+i+'"]');if(s&&typeof t==='string'&&s.textContent!==t)s.textContent=t});
var x=document.getElementById('pnx-live');if(!x){x=document.createElement('style');x.id='pnx-live';(document.head||document.documentElement).appendChild(x)}
x.textContent=String(d.extra||'')});</script>`;

/** The restyler straight after the policy. */
export function withRestyle(doc: string): string {
  const at = doc.indexOf(META);
  return at < 0 ? doc : doc.slice(0, at + META.length) + RESTYLE + doc.slice(at + META.length);
}

/* Two versions side by side move together: each says how far down it is, as a share, and
 * goes where it is told. Being told doesn't count as moving, or they would chase each other. */
const SCROLLER = `<script>(function(){var told=0,due=0;function box(){return document.scrollingElement||document.documentElement}
function room(){var b=box();return b.scrollHeight-b.clientHeight}
addEventListener('scroll',function(){if(Date.now()<told||due)return;due=requestAnimationFrame(function(){due=0;var r=room();parent.postMessage({pnxScrolled:r>0?box().scrollTop/r:0},'*')})},{passive:true});
addEventListener('message',function(e){if(e.source!==parent||!e.data||typeof e.data.pnxScrollTo!=='number')return;told=Date.now()+120;box().scrollTop=e.data.pnxScrollTo*room()});})();</script>`;

/** The scroller straight after the policy. */
export function withScroller(doc: string): string {
  const at = doc.indexOf(META);
  return at < 0 ? doc : doc.slice(0, at + META.length) + SCROLLER + doc.slice(at + META.length);
}

/** An element the person pointed at in a page. */
export interface PickedElement {
  tag: string;
  text: string;
  /** The opening of its HTML, enough to find it in the page's source. */
  outer: string;
  /** A short selector-like path, e.g. `main#app > section.hero > button`. */
  path: string;
  /** Its number in the source (elementEdit.ts), or null when a script drew it. */
  e?: number | null;
  /** There is a larger part around it to choose instead. */
  up?: boolean;
  /** How it looks now, as the browser says it. */
  look?: { color: string; background: string; size: number; weight: number; align: string };
}

/** A change to one element of the running page, while the person tries it. */
export type PageEdit = { e: number; style?: Record<string, string | null>; text?: string; remove?: true; move?: 1 | -1 };
export type FrameHandle = { edit: (change: PageEdit) => void; up: () => void; scrollTo: (share: number) => void };

/** The largest recording a page may hand over (about ten minutes at 1080p). */
export const MAX_VIDEO_BYTES = 600 * 1024 * 1024;
const SAVABLE = /^(video\/(mp4|webm)|audio\/(mp4|webm|ogg|wav|mpeg))$/;

export function ArtifactFrame({
  html,
  title,
  className,
  onRuntimeError,
  onSave,
  onDownload,
  storage,
  onEscape,
  restyle,
  picking = false,
  onPick,
  onPickCancel,
  selected,
  handle,
  onScrolled,
}: {
  html: string;
  title: string;
  className?: string;
  /** Called with each error the page throws while it runs. */
  onRuntimeError?: (message: string, early: boolean) => void;
  /** A page recorded itself (a motion-graphics piece's Save video, a music
   *  piece's Save audio): the file, for the app to save. The page cannot
   *  download anything itself. */
  onSave?: (file: Blob, name: string) => void;
  /** A file the page offered for download (its own Download button), for the
   *  app to save. Only sent right after the person used the page. */
  onDownload?: (file: Blob, name: string) => void;
  /** Keep the page's localStorage: `initial()` is read each time the page is
   *  (re)built, `onChange` gets every new state. Without it, storage lasts as
   *  long as the page. */
  storage?: { initial: () => Record<string, string>; onChange: (data: Record<string, string>) => void };
  /** New text for the page's `<style data-pnx-s>` blocks, and rules of our own after them.
   *  Applied while it runs; `null` when there is nothing to say, undefined for never. */
  restyle?: { texts: string[]; extra: string } | null;
  /** Escape pressed in the page and not used by it: give focus back. */
  onEscape?: () => void;
  /** Point-and-ask: while true, a click in the page picks an element. */
  picking?: boolean;
  onPick?: (el: PickedElement) => void;
  /** Escape inside the page while picking. */
  onPickCancel?: () => void;
  /** The element outlined as chosen, by its number; put back after the page restarts. */
  selected?: number | null;
  handle?: Ref<FrameHandle>;
  /** How far down the page is, 0 to 1, each time it moves by itself. */
  onScrolled?: (share: number) => void;
}) {
  const libs = useArtifactLibScripts(html);
  const doc = useMemo(() => {
    // Wait for the libraries rather than run the page without them.
    if (libs === null) return '';
    let d = withArtifactCsp(html, libs, storage ? storage.initial() : null);
    if (onRuntimeError) d = withErrorProbe(d);
    if (onPick) d = withPicker(d);
    if (restyle !== undefined) d = withRestyle(d);
    if (onScrolled) d = withScroller(d);
    return countFromPage(d, html);
    // `storage` is read, not watched: the page's own writes must not rebuild it.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [html, libs, !!onRuntimeError, !!onPick, !!storage, restyle !== undefined, !!onScrolled]);
  const frame = useRef<HTMLIFrameElement>(null);
  const report = useRef(onRuntimeError);
  report.current = onRuntimeError;
  const save = useRef(onSave);
  save.current = onSave;
  const download = useRef(onDownload);
  download.current = onDownload;
  const keep = useRef(storage);
  keep.current = storage;
  const lastDownload = useRef(0);
  const escape = useRef(onEscape);
  escape.current = onEscape;
  const picked = useRef(onPick);
  picked.current = onPick;
  const cancelled = useRef(onPickCancel);
  cancelled.current = onPickCancel;
  const pickingRef = useRef(picking);
  pickingRef.current = picking;
  const scrolled = useRef(onScrolled);
  scrolled.current = onScrolled;
  const say = (message: object) => frame.current?.contentWindow?.postMessage(message, '*');
  const tell = (on: boolean) => say({ pnxPick: on });
  const choose = () => { if (selected !== undefined) say({ pnxSelect: selected }); };
  useImperativeHandle(handle, () => ({ edit: (change) => say({ pnxEdit: change }), up: () => say({ pnxUp: true }), scrollTo: (share) => say({ pnxScrollTo: share }) }));
  const dress = () => { if (restyle) frame.current?.contentWindow?.postMessage({ pnxStyle: restyle }, '*'); };
  useEffect(dress, [restyle, doc]);
  // The page only listens once it has loaded, and again after each refresh.
  useEffect(() => { tell(picking); }, [picking, doc]);
  useEffect(choose, [selected]); // eslint-disable-line react-hooks/exhaustive-deps
  // Before the browser paints: a short page can run, break and say so sooner than an ordinary
  // effect starts listening (seen in Safari), and then nobody was told.
  useLayoutEffect(() => {
    const onMessage = (e: MessageEvent) => {
      // Only this frame's page, and only the probe's message shape.
      if (e.source !== frame.current?.contentWindow) return;
      const data = e.data as { pnxArtifactError?: unknown; pnxVideo?: unknown; pnxAudio?: unknown; name?: unknown; pnxPicked?: unknown; pnxPickCancel?: unknown; pnxDownload?: unknown; pnxStorage?: unknown; pnxEscape?: unknown; pnxEarly?: unknown; pnxScrolled?: unknown } | null;
      if (data?.pnxEscape === true && !pickingRef.current) escape.current?.();
      // A file the page offered: a sane size, at most one a second.
      const file = data?.pnxDownload;
      if (file instanceof Blob && file.size > 0 && file.size <= MAX_DOWNLOAD_BYTES && Date.now() - lastDownload.current > 1000) {
        lastDownload.current = Date.now();
        download.current?.(file, typeof data?.name === 'string' ? data.name.slice(0, 120) : 'download');
      }
      // The page's localStorage, whole: text keys and values only.
      const st = data?.pnxStorage;
      if (st && typeof st === 'object' && !Array.isArray(st)
          && Object.values(st as Record<string, unknown>).every((v) => typeof v === 'string')) {
        keep.current?.onChange(st as Record<string, string>);
      }
      const p = data?.pnxPicked as Partial<PickedElement> | undefined;
      if (p && typeof p.tag === 'string' && typeof p.path === 'string') {
        picked.current?.({
          tag: p.tag.slice(0, 20),
          text: typeof p.text === 'string' ? p.text.slice(0, 160) : '',
          outer: typeof p.outer === 'string' ? p.outer.slice(0, 500) : '',
          path: p.path.slice(0, 200),
          e: typeof p.e === 'number' && Number.isInteger(p.e) ? p.e : null,
          up: p.up === true,
          ...(p.look && typeof p.look.color === 'string' ? { look: { color: p.look.color.slice(0, 60), background: String(p.look.background).slice(0, 60), size: Number(p.look.size) || 16, weight: Number(p.look.weight) || 400, align: String(p.look.align).slice(0, 12) } } : {}),
        });
      }
      if (data?.pnxPickCancel === true) cancelled.current?.();
      const m = data?.pnxArtifactError;
      if (typeof m === 'string') report.current?.(m, data?.pnxEarly === true);
      const moved = data?.pnxScrolled;
      if (typeof moved === 'number' && moved >= 0 && moved <= 1.01) scrolled.current?.(Math.min(1, moved));
      // A recording it made of itself: a real video or audio file of sane
      // size, nothing else.
      const v = data?.pnxVideo ?? data?.pnxAudio;
      if (v instanceof Blob && SAVABLE.test(v.type) && v.size > 0 && v.size < MAX_VIDEO_BYTES) {
        save.current?.(v, typeof data?.name === 'string' ? data.name.slice(0, 80) : 'recording');
      }
    };
    window.addEventListener('message', onMessage);
    return () => window.removeEventListener('message', onMessage);
  }, []);
  return (
    <iframe
      ref={frame}
      title={title}
      srcDoc={doc}
      sandbox={ARTIFACT_SANDBOX}
      referrerPolicy="no-referrer"
      onLoad={() => { tell(picking); dress(); choose(); }}
      className={className}
      // A white page, as in a browser: a page that sets no background must
      // not inherit the app's dark theme and turn its own black text invisible.
      style={{ width: '100%', flex: 1, minHeight: 320, border: 0, background: '#fff' }}
    />
  );
}
