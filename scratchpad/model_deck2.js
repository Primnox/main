const pptxgen = require('pptxgenjs');
const path = require('path');
const { execFileSync } = require('child_process');
const { applyTheme } = require(path.resolve(process.cwd(), 'pptx_skill/scripts/apply_theme.js'));

const THEME = {
  name: 'Solar Classroom',
  headFontFace: 'Cambria',
  bodyFontFace: 'Calibri',
  colors: { dk1: '0B1F3A', lt1: 'FFFFFF', dk2: '1F3B63', lt2: 'EEF3F8', accent1: 'F5A623', accent2: '1E6FD9', accent3: '1F8A7D', accent4: 'E4572E', accent5: '7A8CA5', accent6: 'FFD166', hlink: '1E6FD9', folHlink: '7A8CA5' }
};

async function main() {
  const pres = new pptxgen();
  pres.layout = 'LAYOUT_16x9';
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  pres.title = 'How solar panels work';
  const C = pres.SchemeColor;
  const none = () => ({ type: 'none' });
  const txt = (slide, text, o) => slide.addText(text, Object.assign({ isTextBox: true, margin: 0 }, o));
  const circleNum = (slide, n, x, y, d, fillColor, textColor, name) => {
    slide.addShape(pres.shapes.OVAL, { x: x, y: y, w: d, h: d, fill: { color: fillColor }, line: none(), objectName: name + ' circle' });
    txt(slide, String(n), { x: x, y: y, w: d, h: d, align: 'center', valign: 'middle', fontSize: 18, bold: true, color: textColor, objectName: name + ' number' });
  };

  pres.defineSlideMaster({
    title: 'TITLE_DARK',
    background: { color: C.text1 },
    objects: [
      { placeholder: { options: { name: 'title', type: 'title', x: 0.6, y: 1.3, w: 5.6, h: 1.8, fontSize: 40, bold: true, color: C.background1, valign: 'bottom', margin: 0 }, text: '' } },
      { placeholder: { options: { name: 'body', type: 'body', x: 0.6, y: 3.3, w: 5.6, h: 0.6, fontSize: 18, color: C.accent6, valign: 'top', margin: 0 }, text: '' } }
    ]
  });
  pres.defineSlideMaster({
    title: 'CONTENT',
    background: { color: C.background1 },
    objects: [
      { placeholder: { options: { name: 'title', type: 'title', x: 0.6, y: 0.4, w: 8.8, h: 0.8, fontSize: 36, bold: true, color: C.text1, valign: 'middle', margin: 0 }, text: '' } }
    ],
    slideNumber: { x: 8.9, y: 5.2, w: 0.5, h: 0.3, color: C.accent5, fontSize: 10, align: 'right' }
  });
  pres.defineSlideMaster({
    title: 'CLOSE_DARK',
    background: { color: C.text1 },
    objects: [
      { placeholder: { options: { name: 'title', type: 'title', x: 0.6, y: 0.4, w: 8.8, h: 0.8, fontSize: 36, bold: true, color: C.background1, valign: 'middle', margin: 0 }, text: '' } }
    ]
  });

  // ---------- Slide 1: title ----------
  pres.addSection({ title: 'Opening' });
  let s = pres.addSlide({ masterName: 'TITLE_DARK', sectionTitle: 'Opening' });
  s.addText([{ text: 'From sunlight', options: { breakLine: true } }, { text: 'to electricity' }], { placeholder: 'title' });
  s.addText('How solar panels work', { placeholder: 'body' });
  s.addShape(pres.shapes.OVAL, { x: 6.3, y: 1.1, w: 3.4, h: 3.4, fill: { color: C.accent1, transparency: 88 }, line: none(), objectName: 'Sun halo outer' });
  s.addShape(pres.shapes.OVAL, { x: 6.8, y: 1.6, w: 2.4, h: 2.4, fill: { color: C.accent1, transparency: 70 }, line: none(), objectName: 'Sun halo inner' });
  s.addShape(pres.shapes.OVAL, { x: 7.25, y: 2.05, w: 1.5, h: 1.5, fill: { color: C.accent1 }, line: none(), objectName: 'Sun core' });
  s.addNotes('Hook: ask who has seen solar panels on a roof or a calculator. Tell them that by the end they will be able to explain, step by step, how light becomes electricity. About 1 minute.');

  // ---------- Slide 2: big idea ----------
  pres.addSection({ title: 'How it works' });
  s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: 'How it works' });
  s.addText('The big idea', { placeholder: 'title' });
  txt(s, 'A solar panel turns light straight into electricity. No fuel, no moving parts.', { x: 0.6, y: 1.3, w: 8.8, h: 0.5, fontSize: 16, color: C.text2, valign: 'top', objectName: 'Intro line' });
  const flow = [
    { h: 'Sunlight', d: 'Light arrives as packets of energy: photons.' },
    { h: 'Solar cells', d: 'Silicon absorbs the light and frees electrons.' },
    { h: 'Inverter', d: 'Converts DC power into AC power.' },
    { h: 'Your home', d: 'Runs lights and phones, or feeds the grid.' }
  ];
  flow.forEach((f, i) => {
    const x = 0.6 + i * 2.3;
    const y0 = 2.2;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: x, y: y0, w: 1.9, h: 2.6, rectRadius: 0.12, fill: { color: C.background2 }, line: none(), objectName: 'Step ' + (i + 1) + ' card' });
    circleNum(s, i + 1, x + 0.2, y0 + 0.2, 0.6, C.accent1, C.text1, 'Step ' + (i + 1));
    txt(s, f.h, { x: x + 0.2, y: y0 + 0.95, w: 1.5, h: 0.4, fontSize: 16, bold: true, color: C.text1, valign: 'top', objectName: 'Step ' + (i + 1) + ' heading' });
    txt(s, f.d, { x: x + 0.2, y: y0 + 1.4, w: 1.5, h: 1.0, fontSize: 14, color: C.text2, valign: 'top', objectName: 'Step ' + (i + 1) + ' text' });
    if (i < 3) {
      s.addShape(pres.shapes.RIGHT_ARROW, { x: x + 1.98, y: y0 + 1.15, w: 0.24, h: 0.3, fill: { color: C.accent5 }, line: none(), objectName: 'Arrow ' + (i + 1) });
    }
  });
  s.addNotes('Walk left to right. Key point: there is no engine or turbine. Light goes in, electricity comes out. The inverter is needed because panels make DC (one-way current) but home sockets use AC.');

  // ---------- Slide 3: inside a cell ----------
  s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: 'How it works' });
  s.addText('Inside a solar cell', { placeholder: 'title' });
  const layers = [
    { label: 'Sunlight enters', fill: C.accent2, tr: 75, color: C.text1, head: 'Glass cover', desc: 'Protects the cell, lets light in' },
    { label: 'n-type', fill: C.accent2, tr: 0, color: C.background1, head: 'n-type silicon', desc: 'Extra electrons, slightly negative' },
    { label: 'p–n junction', fill: C.accent1, tr: 0, color: C.text1, head: 'The p–n junction', desc: 'An electric field forms here' },
    { label: 'p-type', fill: C.accent4, tr: 0, color: C.background1, head: 'p-type silicon', desc: 'Missing electrons, slightly positive' },
    { label: 'Metal contact', fill: C.accent5, tr: 0, color: C.text1, head: 'Metal contacts', desc: 'Carry the current out of the cell' }
  ];
  layers.forEach((L, i) => {
    const y = 1.5 + i * 0.7;
    s.addShape(pres.shapes.RECTANGLE, { x: 0.6, y: y, w: 4.4, h: 0.68, fill: { color: L.fill, transparency: L.tr }, line: none(), objectName: 'Layer ' + (i + 1) });
    txt(s, L.label, { x: 0.6, y: y, w: 4.4, h: 0.68, align: 'center', valign: 'middle', fontSize: 16, bold: true, color: L.color, objectName: 'Layer ' + (i + 1) + ' label' });
    s.addShape(pres.shapes.LINE, { x: 5.05, y: y + 0.34, w: 0.3, h: 0, line: { color: C.accent5, width: 1 }, objectName: 'Layer ' + (i + 1) + ' pointer' });
    txt(s, [
      { text: L.head, options: { bold: true, fontSize: 16, color: C.text1, breakLine: true } },
      { text: L.desc, options: { fontSize: 14, color: C.text2 } }
    ], { x: 5.5, y: y, w: 3.9, h: 0.68, valign: 'middle', objectName: 'Layer ' + (i + 1) + ' description' });
  });
  s.addNotes('A solar cell is a sandwich of two slightly different silicon layers. n-type has spare electrons, p-type has gaps (holes) where electrons could sit. Where they meet, an electric field forms. That field is the one-way push that makes the whole thing work.');

  // ---------- Slide 4: photovoltaic effect ----------
  s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: 'How it works' });
  s.addText('The photovoltaic effect', { placeholder: 'title' });
  const eff = [
    'A photon (a packet of light) hits the silicon.',
    'It knocks an electron loose from its atom.',
    'The electric field at the junction pushes the electron one way.',
    'Electrons flow round the circuit. That flow is current.'
  ];
  eff.forEach((t, i) => {
    const y = 1.5 + i * 0.9;
    circleNum(s, i + 1, 0.6, y + 0.1, 0.5, C.accent1, C.text1, 'Effect ' + (i + 1));
    txt(s, t, { x: 1.3, y: y, w: 4.5, h: 0.7, valign: 'middle', fontSize: 16, color: C.text1, objectName: 'Effect ' + (i + 1) + ' text' });
  });
  [['PHOTO', 'means light'], ['VOLTAIC', 'means voltage, an electrical push']].forEach((w, i) => {
    const y = 1.5 + i * 1.8;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 6.2, y: y, w: 3.2, h: 1.5, rectRadius: 0.12, fill: { color: C.background2 }, line: none(), objectName: 'Word card ' + (i + 1) });
    txt(s, [
      { text: w[0], options: { fontSize: 32, bold: true, color: C.accent2, breakLine: true } },
      { text: w[1], options: { fontSize: 14, color: C.text2 } }
    ], { x: 6.5, y: y, w: 2.6, h: 1.5, valign: 'middle', objectName: 'Word ' + (i + 1) });
  });
  s.addNotes('This is the core slide. Photon in, electron freed, junction pushes it, current flows. Name origin: photo = light, voltaic = voltage. Ask: why does the electron not just fall back? Answer: the junction field keeps pushing it the same way.');

  // ---------- Slide 5: cell to home ----------
  s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: 'How it works' });
  s.addText('From one cell to your home', { placeholder: 'title' });
  s.addShape(pres.shapes.RECTANGLE, { x: 0.5, y: 1.5, w: 2.21, h: 3.57, fill: { color: C.accent5 }, line: none(), objectName: 'Panel frame' });
  for (let r = 0; r < 10; r++) {
    for (let c = 0; c < 6; c++) {
      s.addShape(pres.shapes.RECTANGLE, { x: 0.6 + c * 0.34, y: 1.6 + r * 0.34, w: 0.31, h: 0.31, fill: { color: C.text2 }, line: none(), objectName: 'Cell ' + (r * 6 + c + 1) });
    }
  }
  const stats = [
    { n: '~0.5 V', d: 'One silicon cell makes only about half a volt.' },
    { n: '≈ 30 V', d: '60 cells wired in a row add up: 60 × 0.5 V ≈ 30 V.' },
    { n: 'DC → AC', d: 'An inverter turns DC from the panels into the AC your home uses.' }
  ];
  stats.forEach((st, i) => {
    const y = 1.5 + i * 1.285;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 3.2, y: y, w: 6.2, h: 1.0, rectRadius: 0.12, fill: { color: C.background2 }, line: none(), objectName: 'Stat card ' + (i + 1) });
    txt(s, st.n, { x: 3.45, y: y, w: 2.2, h: 1.0, valign: 'middle', fontSize: 32, bold: true, color: C.accent2, objectName: 'Stat ' + (i + 1) + ' number' });
    txt(s, st.d, { x: 5.8, y: y, w: 3.4, h: 1.0, valign: 'middle', fontSize: 14, color: C.text1, objectName: 'Stat ' + (i + 1) + ' label' });
  });
  s.addNotes('The grid is a classic 60-cell panel. One cell is weak, so cells are wired in series and their voltages add. Modern panels vary (54, 72, half-cut cells), so treat 60 as a typical example, not a rule.');

  // ---------- Slide 6: what changes output ----------
  pres.addSection({ title: 'Real world' });
  s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: 'Real world' });
  s.addText('What changes the output', { placeholder: 'title' });
  const cols = [
    { x: 0.6, sign: '+', fill: C.accent3, head: 'Boosts it', items: ['Bright, direct sunlight', 'Facing the Sun at the right angle', 'Cool temperatures', 'Clean glass'] },
    { x: 5.2, sign: '–', fill: C.accent4, head: 'Cuts it', items: ['Shade from trees or buildings', 'Cloud cover', 'Overheating', 'Dust and dirt on the glass'] }
  ];
  cols.forEach((c, i) => {
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: c.x, y: 1.5, w: 4.2, h: 3.4, rectRadius: 0.12, fill: { color: C.background2 }, line: none(), objectName: 'Column ' + (i + 1) + ' card' });
    circleNum(s, c.sign, c.x + 0.3, 1.75, 0.55, c.fill, C.background1, 'Column ' + (i + 1));
    txt(s, c.head, { x: c.x + 1.05, y: 1.75, w: 2.8, h: 0.55, valign: 'middle', fontSize: 22, bold: true, color: C.text1, objectName: 'Column ' + (i + 1) + ' heading' });
    txt(s, c.items.map((t, k) => ({ text: t, options: { bullet: true, breakLine: k < c.items.length - 1 } })), { x: c.x + 0.3, y: 2.5, w: 3.6, h: 2.2, valign: 'top', fontSize: 16, color: C.text1, paraSpaceAfter: 8, objectName: 'Column ' + (i + 1) + ' list' });
  });
  s.addNotes('Surprise for students: heat hurts. Panels work better on a cool, clear day than a scorching one, because heat makes electrons in the silicon jostle and lowers the voltage. Shade on even one cell can drag down a whole string.');

  // ---------- Slide 7: takeaways ----------
  s = pres.addSlide({ masterName: 'CLOSE_DARK', sectionTitle: 'Real world' });
  s.addText('Key takeaways', { placeholder: 'title' });
  const keys = [
    'Light knocks electrons loose in silicon.',
    'The p–n junction pushes them one way, making current.',
    'Cells make a panel; an inverter makes the power usable.'
  ];
  keys.forEach((t, i) => {
    const y = 1.6 + i * 1.1;
    circleNum(s, i + 1, 0.6, y + 0.15, 0.6, C.accent1, C.text1, 'Takeaway ' + (i + 1));
    txt(s, t, { x: 1.4, y: y, w: 4.4, h: 0.9, valign: 'middle', fontSize: 18, color: C.background1, objectName: 'Takeaway ' + (i + 1) + ' text' });
  });
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 6.2, y: 1.5, w: 3.2, h: 3.2, rectRadius: 0.12, fill: { color: C.text2 }, line: none(), objectName: 'Question card' });
  txt(s, [
    { text: 'Think about it', options: { fontSize: 16, bold: true, color: C.accent6, breakLine: true } },
    { text: 'Why does a panel still make some electricity on a cloudy day?', options: { fontSize: 20, color: C.background1 } }
  ], { x: 6.5, y: 1.5, w: 2.6, h: 3.2, valign: 'middle', objectName: 'Question text' });
  s.addNotes('Give them a minute to discuss in pairs. Answer: clouds block or scatter some light but not all of it, so photons still reach the cells. Output drops, it does not hit zero.');

  await pres.writeFile({ fileName: 'deck.pptx' });
  await applyTheme('deck.pptx', THEME);
  const { spawnSync } = require('child_process');
  for (const script of ['pptx_skill/scripts/office/validate.py', 'pptx_skill/scripts/slide_text.py']) {
    const r = spawnSync('python', [script, 'deck.pptx'], { encoding: 'utf8' });
    console.log('== ' + script + ' exit ' + r.status + (r.error ? ' ' + r.error : ''));
    console.log((r.stdout || '') + (r.stderr || ''));
  }
}

main().catch((e) => { console.error(e); process.exit(1); });
