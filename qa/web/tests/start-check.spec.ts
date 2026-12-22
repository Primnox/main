/* A page just made is tried once, unseen, by pressing its Start (packages/ui/src/lib/startTry.ts). Saying a
 * page is broken costs a person a message, so most of these are pages that are fine in awkward ways. */
import { expect, test, type Page } from '@playwright/test';
import { startTry } from '../../../packages/ui/src/lib/startTry';

const BOARD = '<canvas id=c width=300 height=300></canvas>';
const DRAW = "var c=document.getElementById('c'),g=c.getContext('2d'),x=20,on=0;function draw(){g.fillStyle='#fff';g.fillRect(0,0,300,300);g.fillStyle='#000';g.fillRect(x,100,30,30)}";
const each = (step: string) => `(function l(){${step};draw();requestAnimationFrame(l)})()`;
const START = '<button onclick="on=1">Start</button>';
const page = (body: string, js = '') => `<!doctype html><html><head>${startTry}</head><body>${body}<script>${js}</script></body></html>`;

type Verdict = { name: string; drawing: boolean } | null;
async function verdict(p: Page, html: string): Promise<{ said: Verdict; focus: string }> {
  await p.setContent('<input id=box>');
  await p.locator('#box').focus();
  return p.evaluate(
    (doc) =>
      new Promise((done) => {
        const f = document.createElement('iframe');
        f.setAttribute('sandbox', 'allow-scripts allow-forms');
        f.setAttribute('inert', '');
        f.style.cssText = 'position:fixed;left:0;top:0;width:800px;height:640px;opacity:0;pointer-events:none';
        addEventListener('message', (e) => {
          if (e.source === f.contentWindow && e.data && 'pnxStart' in e.data) done({ said: e.data.pnxStart, focus: document.activeElement?.id ?? '' });
        });
        f.srcdoc = doc;
        document.body.appendChild(f);
      }),
    html,
  );
}

const FINE: Record<string, string> = {
  'runs by itself': page(BOARD + START, DRAW + each('if(on)x++')),
  'waits for an arrow key': page(BOARD + START, `${DRAW}var go=0;addEventListener('keydown',function(e){if(e.key==='ArrowRight'&&on)go=1});${each('if(go)x+=2')}`),
  'waits for the space bar': page(BOARD + START, `${DRAW}addEventListener('keydown',function(e){if(e.code==='Space'&&on)x+=20});${each('')}`),
  'pauses on the space bar, and runs after Enter': page(`${BOARD + START}<b id=s></b>`, `${DRAW}var p=0,go=0;addEventListener('keydown',function(e){if(e.code==='Space'){p=!p;document.getElementById('s').textContent=p?'Paused':''}if(e.key==='Enter'&&on)go=1});${each('if(go&&!p)x+=2')}`),
  'answers only a press on the board': page(BOARD + START, `${DRAW}c.onclick=function(){if(on)x+=40};${each('')}`),
  'answers only where there is a piece': page(BOARD + START, `${DRAW}var pick=0;c.onclick=function(e){if(on&&e.clientY-c.getBoundingClientRect().top>225)pick=1};(function l(){draw();if(pick)g.fillRect(9,250,20,20);requestAnimationFrame(l)})()`),
  'shows its cards, with an idle timer': page('<button onclick="b.innerHTML=\'<i>A</i><i>B</i>\'">Start</button><div id=b></div>', 'setInterval(function(){},1000)'),
  'a countdown in words': page('<button onclick="on=1">Start timer</button><p id=t>120</p>', "var on=0,n=120;setInterval(function(){if(on)document.getElementById('t').textContent=--n},1000)"),
  'moves by CSS': page('<style>@keyframes m{to{transform:translateX(90px)}}.go{animation:m 9s linear infinite}</style><div id=d>o</div><button onclick="d.className=\'go\'">Start</button>', 'setInterval(function(){},999)'),
  'a form that wants filling in first': page('<form onsubmit="return false"><input required><button>Start</button></form>'),
  'music, which nobody can see': page('<button>Play music</button>'),
  'nothing to start': page('<h1>Tea</h1>'),
  'takes the focus again and again': page(`${BOARD + START}<input id=i>`, `${DRAW}setInterval(function(){document.getElementById('i').focus();window.focus();if(on)x++;draw()},30)`),
};
const STUCK: Record<string, [html: string, drawing: boolean]> = {
  // The one it was written for: the clock is set back on every frame. It can still pause, and its overlay fades.
  'a clock set back on every frame': [
    page(
      `${BOARD}<div id=o style="transition:opacity 600ms"><b id=w>Snake</b><button id=s>Start</button></div>`,
      `${DRAW}var st='ready',last=0,acc=0,o=document.getElementById('o'),w=document.getElementById('w');function sync(){o.style.opacity=st==='playing'?0:1;w.textContent=st==='paused'?'Paused':'Snake'}
document.getElementById('s').onclick=function(){st='playing';sync();again()};addEventListener('keydown',function(e){if(e.code==='Space'){st=st==='playing'?'paused':'playing';sync();again()}});
function again(){last=0;requestAnimationFrame(loop)}function loop(now){if(!last)last=now;acc+=now-last;last=now;if(acc>150){acc=0;x+=20}draw();if(st==='playing')again()}`,
    ),
    true,
  ],
  'a Start that does nothing': [page(`${BOARD}<button onclick="strat()">Start</button>`, `${DRAW}function strat(){}`), false],
  'a Start that throws': [page(`${BOARD}<button onclick="nope()">Start</button>`, DRAW), false],
  'words to tap, and then nothing': [page(`${BOARD}<div id=t>Tap to start</div>`, `${DRAW}document.getElementById('t').onclick=function(){this.style.display='none'};${each('')}`), true],
};

for (const [name, html] of Object.entries(FINE))
  test(`START says nothing about a page that ${name}`, async ({ page: p }) => {
    expect(await verdict(p, html)).toEqual({ said: null, focus: 'box' });
  });
for (const [name, [html, drawing]] of Object.entries(STUCK))
  test(`START notices ${name}`, async ({ page: p }) => {
    const { said, focus } = await verdict(p, html);
    expect(said).toMatchObject({ drawing });
    expect(focus).toBe('box');
  });
