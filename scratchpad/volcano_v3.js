const pptxgen = require('pptxgenjs');
const { applyTheme } = require('./pptx_skill/scripts/apply_theme.js');
const { execFileSync } = require('child_process');

const THEME = { name: 'Volcano', headFontFace: 'Cambria', bodyFontFace: 'Calibri', colors: { dk1: '1C1917', lt1: 'FFFFFF', dk2: '44403C', lt2: 'F5EFEA', accent1: 'D9480F', accent2: 'F59F00', accent3: '7C2D12', accent4: '57534E', accent5: 'A8A29E', accent6: 'B91C1C', hlink: 'D9480F', folHlink: '7C2D12' } };

(async () => {
  const pres = new pptxgen();
  pres.layout = 'LAYOUT_16x9';
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  pres.title = 'Volcanoes';
  const C = pres.SchemeColor;
  const S = Object.assign({}, pres.shapes, { TRIANGLE: pres.shapes.ISOSCELES_TRIANGLE });
  const tp = (o) => Object.assign({ isTextBox: true, margin: 0, color: C.text1, fontSize: 14, valign: 'top' }, o);

  pres.defineSlideMaster({ title: 'TITLE', objects: [
    { rect: { x: 0, y: 0, w: 10, h: 5.625, fill: { color: C.text1 } } },
    { placeholder: { options: { name: 'title', type: 'title', x: 0.6, y: 1.4, w: 5.2, h: 1.7, fontSize: 44, bold: true, color: C.background1, margin: 0, valign: 'top' }, text: '' } }
  ] });
  pres.defineSlideMaster({ title: 'DARK', objects: [
    { rect: { x: 0, y: 0, w: 10, h: 5.625, fill: { color: C.text1 } } },
    { placeholder: { options: { name: 'title', type: 'title', x: 0.6, y: 0.4, w: 8.8, h: 0.9, fontSize: 36, bold: true, color: C.background1, margin: 0, valign: 'top' }, text: '' } }
  ] });
  pres.defineSlideMaster({ title: 'LIGHT', slideNumber: { x: 9.0, y: 5.15, w: 0.5, h: 0.3, fontSize: 10, color: '78716C' }, objects: [
    { placeholder: { options: { name: 'title', type: 'title', x: 0.6, y: 0.4, w: 8.8, h: 0.9, fontSize: 36, bold: true, color: C.text1, margin: 0, valign: 'top' }, text: '' } }
  ] });

  // 1 Title
  pres.addSection({ title: 'Intro' });
  let s = pres.addSlide({ masterName: 'TITLE', sectionTitle: 'Intro' });
  s.addText('Volcanoes', { placeholder: 'title' });
  s.addText('How they form, where they are and why they matter', tp({ x: 0.6, y: 3.3, w: 4.8, h: 0.9, fontSize: 18, color: C.accent5 }));
  s.addShape(S.TRIANGLE, { x: 5.6, y: 2.2, w: 3.8, h: 2.6, fill: { color: C.accent3 }, line: { color: C.accent3 }, objectName: 'Volcano cone' });
  s.addShape(S.OVAL, { x: 7.35, y: 1.55, w: 0.3, h: 0.3, fill: { color: C.accent1 }, line: { color: C.accent1 }, objectName: 'Ember 1' });
  s.addShape(S.OVAL, { x: 7.85, y: 1.1, w: 0.2, h: 0.2, fill: { color: C.accent2 }, line: { color: C.accent2 }, objectName: 'Ember 2' });
  s.addShape(S.OVAL, { x: 7.05, y: 1.05, w: 0.15, h: 0.15, fill: { color: C.accent2 }, line: { color: C.accent2 }, objectName: 'Ember 3' });

  // 2 Anatomy
  pres.addSection({ title: 'Science' });
  s = pres.addSlide({ masterName: 'LIGHT', sectionTitle: 'Science' });
  s.addText('Inside a volcano', { placeholder: 'title' });
  s.addShape(S.RECTANGLE, { x: 0.6, y: 4.3, w: 4.4, h: 0.8, fill: { color: C.accent5 }, line: { color: C.accent5 }, objectName: 'Ground' });
  s.addShape(S.TRIANGLE, { x: 0.8, y: 1.4, w: 4.0, h: 2.9, fill: { color: C.accent4 }, line: { color: C.accent4 }, objectName: 'Cone' });
  s.addShape(S.RECTANGLE, { x: 2.7, y: 1.7, w: 0.2, h: 3.0, fill: { color: C.accent1 }, line: { color: C.accent1 }, objectName: 'Conduit' });
  s.addShape(S.OVAL, { x: 1.9, y: 4.4, w: 1.8, h: 0.6, fill: { color: C.accent1 }, line: { color: C.accent1 }, objectName: 'Magma chamber' });
  const rows = [
    ['Magma chamber', 'Molten rock, called magma, pools underground.'],
    ['Conduit', 'Magma rises through this channel toward the surface.'],
    ['Vent and crater', 'Lava, ash and gas escape where the conduit meets the surface.']
  ];
  rows.forEach((r, i) => {
    s.addText([
      { text: r[0], options: { bold: true, fontSize: 18, color: C.accent1, breakLine: true } },
      { text: r[1], options: { fontSize: 14, color: C.text1 } }
    ], tp({ x: 5.4, y: 1.6 + i * 1.15, w: 4.0, h: 0.95 }));
  });

  // 3 Where
  s = pres.addSlide({ masterName: 'LIGHT', sectionTitle: 'Science' });
  s.addText('Where volcanoes occur', { placeholder: 'title' });
  const stats = [
    ['~1,350', 'potentially active volcanoes on land'],
    ['~75%', 'of active volcanoes ring the Pacific'],
    ['40,000', 'km, the length of the Ring of Fire']
  ];
  stats.forEach((st, i) => {
    const x = 0.6 + i * 3.0;
    s.addShape(S.ROUNDED_RECTANGLE, { x: x, y: 1.7, w: 2.8, h: 2.3, rectRadius: 0.1, fill: { color: C.background2 }, line: { color: C.background2 }, objectName: 'Stat card ' + (i + 1) });
    s.addText(st[0], tp({ x: x + 0.25, y: 1.95, w: 2.3, h: 0.9, fontSize: 44, bold: true, color: C.accent1, valign: 'middle' }));
    s.addText(st[1], tp({ x: x + 0.25, y: 2.95, w: 2.3, h: 0.8 }));
  });
  s.addText('Most volcanoes sit where tectonic plates collide or pull apart. Figures are approximate.', tp({ x: 0.6, y: 4.3, w: 8.8, h: 0.5, fontSize: 16 }));

  // 4 Types
  s = pres.addSlide({ masterName: 'LIGHT', sectionTitle: 'Science' });
  s.addText('Three main types', { placeholder: 'title' });
  const types = [
    ['Shield', 'Gentle slopes built by runny basalt lava. Example: Mauna Loa, Hawaii.', 2.2, 0.7, C.accent1],
    ['Stratovolcano', 'Steep cone of layered lava and ash, often explosive. Example: Mount Fuji, Japan.', 1.6, 1.1, C.accent3],
    ['Cinder cone', 'Small, steep cone of ejected fragments. Example: Paricutin, Mexico.', 1.0, 0.7, C.accent4]
  ];
  types.forEach((t, i) => {
    const x = 0.6 + i * 3.0;
    s.addShape(S.ROUNDED_RECTANGLE, { x: x, y: 1.6, w: 2.8, h: 3.4, rectRadius: 0.1, fill: { color: C.background2 }, line: { color: C.background2 }, objectName: 'Type card ' + (i + 1) });
    s.addShape(S.TRIANGLE, { x: x + 1.4 - t[2] / 2, y: 2.9 - t[3], w: t[2], h: t[3], fill: { color: t[4] }, line: { color: t[4] }, objectName: 'Type icon ' + (i + 1) });
    s.addText(t[0], tp({ x: x + 0.25, y: 3.1, w: 2.3, h: 0.4, fontSize: 20, bold: true }));
    s.addText(t[1], tp({ x: x + 0.25, y: 3.55, w: 2.3, h: 1.35 }));
  });

  // 5 Eruptions chart
  s = pres.addSlide({ masterName: 'LIGHT', sectionTitle: 'Science' });
  s.addText('How big can eruptions get', { placeholder: 'title' });
  s.addChart(pres.charts.BAR, [{ name: 'VEI', labels: ['Tambora 1815', 'Krakatoa 1883', 'St. Helens 1980', 'Pinatubo 1991'], values: [7, 6, 5, 6] }], {
    x: 0.6, y: 1.5, w: 5.5, h: 3.6, barDir: 'col', chartColors: [THEME.colors.accent1],
    showTitle: true, title: 'Volcanic Explosivity Index (VEI)', titleFontSize: 14, titleColor: THEME.colors.dk1, titleFontFace: '+mn-lt',
    showValue: true, dataLabelPosition: 'outEnd', dataLabelFontSize: 12, dataLabelColor: THEME.colors.dk1, dataLabelFontFace: '+mn-lt',
    valAxisMinVal: 0, valAxisMaxVal: 8, valAxisMajorUnit: 1, valAxisLabelColor: THEME.colors.accent4, valAxisLabelFontSize: 12, valAxisLabelFontFace: '+mn-lt',
    catAxisLabelColor: THEME.colors.accent4, catAxisLabelFontSize: 12, catAxisLabelFontFace: '+mn-lt',
    valGridLine: { color: 'E7E5E4', size: 0.5 }, catGridLine: { style: 'none' }, showLegend: false
  });
  s.addText([
    { text: 'Reading the scale', options: { bold: true, fontSize: 18, color: C.accent1, breakLine: true } },
    { text: 'Each VEI step is roughly 10 times more erupted material.', options: { breakLine: true } },
    { text: ' ', options: { breakLine: true, fontSize: 8 } },
    { text: 'Effusive eruptions let lava flow gently. Explosive ones shatter gas-rich magma into ash.' }
  ], tp({ x: 6.5, y: 1.6, w: 2.9, h: 3.2 }));

  // 6 Hazards and benefits
  pres.addSection({ title: 'Impact' });
  s = pres.addSlide({ masterName: 'LIGHT', sectionTitle: 'Impact' });
  s.addText('Hazards and benefits', { placeholder: 'title' });
  const cols = [
    ['Hazards', C.accent3, ['Ash clouds that ground aircraft', 'Pyroclastic flows: fast, scorching gas and rock', 'Lahars: volcanic mudflows', 'Ash and gas that can cool the climate']],
    ['Benefits', C.accent4, ['Fertile soil for farming', 'Geothermal power, as in Iceland', 'Minerals and metal ores', 'New land, as in Hawaii']]
  ];
  cols.forEach((c, i) => {
    const x = 0.6 + i * 4.5;
    s.addShape(S.ROUNDED_RECTANGLE, { x: x, y: 1.6, w: 4.3, h: 3.4, rectRadius: 0.1, fill: { color: C.background2 }, line: { color: C.background2 }, objectName: c[0] + ' card' });
    s.addText(c[0], tp({ x: x + 0.3, y: 1.85, w: 3.7, h: 0.5, fontSize: 22, bold: true, color: c[1] }));
    s.addText(c[2].map((b, j) => ({ text: b, options: { bullet: true, breakLine: j < c[2].length - 1 } })), tp({ x: x + 0.3, y: 2.5, w: 3.7, h: 2.3, paraSpaceAfter: 8 }));
  });

  // 7 Closing
  s = pres.addSlide({ masterName: 'DARK', sectionTitle: 'Impact' });
  s.addText('Living with volcanoes', { placeholder: 'title' });
  const steps = [
    ['Monitor', 'Seismometers, gas sensors and satellites track a volcano, often giving warning before an eruption.'],
    ['Prepare', 'Near active volcanoes, know your evacuation zone and route.'],
    ['Respect', 'Most eruptions are small, but the largest can affect the whole planet.']
  ];
  steps.forEach((t, i) => {
    const y = 1.6 + i * 1.15;
    s.addText(String(i + 1), { shape: S.OVAL, x: 0.6, y: y, w: 0.7, h: 0.7, fill: { color: C.accent1 }, line: { color: C.accent1 }, color: C.background1, bold: true, fontSize: 20, align: 'center', valign: 'middle', objectName: 'Step ' + (i + 1) });
    s.addText([
      { text: t[0], options: { bold: true, fontSize: 20, color: C.background1, breakLine: true } },
      { text: t[1], options: { fontSize: 14, color: C.background2 } }
    ], tp({ x: 1.6, y: y - 0.05, w: 7.8, h: 0.9 }));
  });

  await pres.writeFile({ fileName: 'deck.pptx' });
  await applyTheme('deck.pptx', THEME);
  execFileSync('python', ['pptx_skill/scripts/office/validate.py', 'deck.pptx'], { stdio: 'inherit' });
  execFileSync('python', ['pptx_skill/scripts/slide_text.py', 'deck.pptx'], { stdio: 'inherit' });
})().catch(function (e) { console.log('ERR', (e && e.stack) || e); process.exit(1); });
