/* Slides as a PowerPoint file: words stay words, shapes stay shapes, so the deck can be worked on there.
 * A slide here is 1280 wide and a PowerPoint one 13.333 inches: one of ours is 9,525 of its units. */
import { pack } from '../web/office/pack';
import type { Zip } from '../web/office/zip';
import { lineEnds, lookOf, paint, padOf, sizeOf, themeOf, type CanvasFile, type Item, type Theme } from './canvas';

const esc = (t: string) => t.replace(/[^\t\n\r -퟿-�]|(?![\ud800-\udbff][\udc00-\udfff])[\ud800-\udbff]/g, '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n';
const A = 'http://schemas.openxmlformats.org/drawingml/2006/main';
const R = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships';
const P = 'http://schemas.openxmlformats.org/presentationml/2006/main';
const NS = `xmlns:a="${A}" xmlns:r="${R}" xmlns:p="${P}"`;
const u = (v: number) => Math.round(v * 9525);
const FACE = { sans: 'Segoe UI', serif: 'Georgia', mono: 'Consolas', hand: 'Segoe Print' };
const GEOM: Partial<Record<Item['k'], string>> = { rect: 'roundRect', note: 'rect', ellipse: 'ellipse', diamond: 'diamond', tri: 'triangle' };

/** A colour as PowerPoint has it: six figures, and how much shows. */
function solid(c: string, see = 1): string {
  const m = /^#([0-9a-f]{6})([0-9a-f]{2})?$/i.exec(c);
  const rgb = /^rgba?\((\d+)[,\s]+(\d+)[,\s]+(\d+)(?:[,\s/]+([\d.]+))?\)$/.exec(c);
  if (!m && !rgb) return c === 'none' ? '<a:noFill/>' : '<a:solidFill><a:srgbClr val="1B1B20"/></a:solidFill>';
  const hex = m ? m[1]! : rgb!.slice(1, 4).map((x) => Number(x).toString(16).padStart(2, '0')).join('');
  const alpha = (m?.[2] ? parseInt(m[2], 16) / 255 : rgb?.[4] ? Number(rgb[4]) : 1) * see;
  return `<a:solidFill><a:srgbClr val="${hex.toUpperCase()}">${alpha < 1 ? `<a:alpha val="${Math.round(alpha * 100000)}"/>` : ''}</a:srgbClr></a:solidFill>`;
}
const frame = (it: Pick<Item, 'x' | 'y' | 'w' | 'h' | 'r'>, flip = '') => `<a:xfrm${it.r ? ` rot="${Math.round(it.r * 60000)}"` : ''}${flip}><a:off x="${u(it.x)}" y="${u(it.y)}"/><a:ext cx="${Math.max(0, u(it.w))}" cy="${Math.max(0, u(it.h))}"/></a:xfrm>`;

function words(it: Item, theme: Theme): string {
  const { ink } = lookOf(it, theme);
  const size = Math.max(100, Math.round(sizeOf(it) * 75));
  const al = { l: 'l', c: 'ctr', r: 'r' }[it.a ?? (it.k === 'text' || it.k === 'note' ? 'l' : 'c')];
  const pad = u(padOf(it.k));
  const rp = `lang="en-US" sz="${size}"${it.b ? ' b="1"' : ''}${it.i ? ' i="1"' : ''}${it.u ? ' u="sng"' : ''} dirty="0"`;
  const face = FACE[it.font ?? theme.font];
  const look = `${solid(ink, it.o)}<a:latin typeface="${face}"/><a:cs typeface="${face}"/>`;
  const paras = (it.t ?? '').split('\n').map((line) => {
    // "• " at the start of a line is a real bullet there.
    const dot = /^[•\-*]\s+/.exec(line);
    const gap = Math.round(size * 12700 * 0.011);
    const pp = dot ? `<a:pPr marL="${gap}" indent="-${gap}" algn="${al}"><a:lnSpc><a:spcPct val="108000"/></a:lnSpc><a:buFont typeface="Arial"/><a:buChar char="•"/></a:pPr>` : `<a:pPr algn="${al}"><a:lnSpc><a:spcPct val="108000"/></a:lnSpc><a:buNone/></a:pPr>`;
    const t = dot ? line.slice(dot[0].length) : line;
    return `<a:p>${pp}${t ? `<a:r><a:rPr ${rp}>${look}</a:rPr><a:t>${esc(t)}</a:t></a:r>` : ''}<a:endParaRPr ${rp}>${look}</a:endParaRPr></a:p>`;
  });
  return `<p:txBody><a:bodyPr wrap="${it.auto ? 'none' : 'square'}" lIns="${pad}" tIns="${pad}" rIns="${pad}" bIns="${pad}" anchor="${{ t: 't', m: 'ctr', b: 'b' }[it.v ?? (it.k === 'text' || it.k === 'note' ? 't' : 'm')]}"><a:noAutofit/></a:bodyPr><a:lstStyle/>${paras.join('')}</p:txBody>`;
}

export async function canvasAsPptx(f: CanvasFile): Promise<Blob> {
  const theme = themeOf(f);
  const [w, h] = f.size ?? [1280, 720];
  const parts = new Map<string, string | Uint8Array>();
  const media = new Map<string, string>();
  const rels = (list: [string, string, string][]) => `${XML}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">${list.map(([id, type, to]) => `<Relationship Id="${id}" Type="${R}/${type}" Target="${to}"/>`).join('')}</Relationships>`;
  const tree = (inner: string) => `<p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>${inner}</p:spTree>`;
  const bg = (c: string) => `<p:bg><p:bgPr>${solid(c)}<a:effectLst/></p:bgPr></p:bg>`;
  const noted = f.pages.some((p) => p.notes);

  f.pages.forEach((page, n) => {
    const links: [string, string, string][] = [['rId1', 'slideLayout', '../slideLayouts/slideLayout1.xml']];
    const find = (id: string) => page.items.find((i) => i.id === id);
    let id = 2;
    const shape = (it: Item): string => {
      const { fill, line, sw } = lookOf(it, theme);
      const name = `name="${esc(it.name || it.t?.split('\n')[0]?.slice(0, 40) || it.k)} ${id}"`;
      const pen = line === 'none' ? '<a:ln><a:noFill/></a:ln>' : `<a:ln w="${u(sw)}" cap="rnd">${solid(line, it.o)}${it.dash ? '<a:prstDash val="dash"/>' : ''}<a:round/></a:ln>`;
      if (it.k === 'line') {
        const [p, q] = lineEnds(it, find);
        const b = { x: Math.min(p[0], q[0]), y: Math.min(p[1], q[1]), w: Math.abs(p[0] - q[0]), h: Math.abs(p[1] - q[1]) };
        const ar = it.ar ?? 1;
        const heads = `${ar === 2 ? '<a:headEnd type="triangle"/>' : ''}${ar ? '<a:tailEnd type="triangle"/>' : ''}`;
        return `<p:cxnSp><p:nvCxnSpPr><p:cNvPr id="${id++}" ${name}/><p:cNvCxnSpPr/><p:nvPr/></p:nvCxnSpPr><p:spPr>${frame(b, `${q[0] < p[0] ? ' flipH="1"' : ''}${q[1] < p[1] ? ' flipV="1"' : ''}`)}<a:prstGeom prst="${it.bend ? 'bentConnector3' : 'line'}"><a:avLst/></a:prstGeom>${pen.replace('</a:ln>', `${heads}</a:ln>`)}</p:spPr></p:cxnSp>`;
      }
      if (it.k === 'image') {
        const m = /^data:image\/(png|jpe?g|gif|webp);base64,([\s\S]+)$/i.exec(it.src ?? '');
        if (!m) return '';
        const ext = m[1]!.toLowerCase().replace('jpg', 'jpeg');
        let file = media.get(it.src!);
        if (!file) {
          file = `image${media.size + 1}.${ext}`;
          media.set(it.src!, file);
          parts.set(`ppt/media/${file}`, Uint8Array.from(atob(m[2]!.replace(/\s/g, '')), (c) => c.charCodeAt(0)));
        }
        const rid = `rId${links.length + 1}`;
        links.push([rid, 'image', `../media/${file}`]);
        return `<p:pic><p:nvPicPr><p:cNvPr id="${id++}" ${name}/><p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr><p:blipFill><a:blip r:embed="${rid}"/><a:stretch><a:fillRect/></a:stretch></p:blipFill><p:spPr>${frame(it)}<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>`;
      }
      let geom = `<a:prstGeom prst="${GEOM[it.k] ?? 'rect'}"><a:avLst>${it.k === 'rect' ? `<a:gd name="adj" fmla="val ${Math.min(50000, Math.round(((it.rd ?? 8) / Math.max(1, Math.min(it.w, it.h))) * 100000))}"/>` : ''}</a:avLst></a:prstGeom>`;
      if (it.k === 'pen') {
        const [gw, gh] = [u(it.w), u(it.h)];
        const pt = (i: number) => `<a:pt x="${Math.round((it.pts![i]! / 1000) * gw)}" y="${Math.round((it.pts![i + 1]! / 1000) * gh)}"/>`;
        geom = `<a:custGeom><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/><a:rect l="0" t="0" r="r" b="b"/><a:pathLst><a:path w="${gw}" h="${gh}" fill="none"><a:moveTo>${pt(0)}</a:moveTo>${Array.from({ length: it.pts!.length / 2 - 1 }, (_, i) => `<a:lnTo>${pt((i + 1) * 2)}</a:lnTo>`).join('')}</a:path></a:pathLst></a:custGeom>`;
      }
      const text = it.k === 'pen' ? '' : words(it.k === 'stamp' ? { ...it, fs: it.h * 0.75, a: 'c', v: 'm' } : it, theme);
      return `<p:sp><p:nvSpPr><p:cNvPr id="${id++}" ${name}/><p:cNvSpPr${it.k === 'text' ? ' txBox="1"' : ''}/><p:nvPr/></p:nvSpPr><p:spPr>${frame(it)}${geom}${it.k === 'text' || it.k === 'pen' || it.k === 'stamp' ? '<a:noFill/>' : solid(fill, it.o)}${it.k === 'text' || it.k === 'stamp' ? '' : pen}</p:spPr>${text}</p:sp>`;
    };
    const inner = page.items.filter((i) => !i.hide).map(shape).join('');
    if (page.notes) {
      links.push([`rId${links.length + 1}`, 'notesSlide', `../notesSlides/notesSlide${n + 1}.xml`]);
      parts.set(`ppt/notesSlides/notesSlide${n + 1}.xml`, `${XML}<p:notes ${NS}><p:cSld>${tree(`<p:sp><p:nvSpPr><p:cNvPr id="2" name="Notes"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="body" idx="1"/></p:nvPr></p:nvSpPr><p:spPr/><p:txBody><a:bodyPr/><a:lstStyle/>${page.notes.split('\n').map((l) => `<a:p>${l ? `<a:r><a:rPr lang="en-US"/><a:t>${esc(l)}</a:t></a:r>` : ''}</a:p>`).join('')}</p:txBody></p:sp>`)}</p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:notes>`);
      parts.set(`ppt/notesSlides/_rels/notesSlide${n + 1}.xml.rels`, rels([['rId1', 'notesMaster', '../notesMasters/notesMaster1.xml'], ['rId2', 'slide', `../slides/slide${n + 1}.xml`]]));
    }
    parts.set(`ppt/slides/slide${n + 1}.xml`, `${XML}<p:sld ${NS}><p:cSld name="${esc(page.name)}">${bg(paint(page.bg, theme, theme.bg))}${tree(inner)}</p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>`);
    parts.set(`ppt/slides/_rels/slide${n + 1}.xml.rels`, rels(links));
  });

  const clr = (name: string, c: string) => `<a:${name}><a:srgbClr val="${c.slice(1).toUpperCase()}"/></a:${name}>`;
  const face = FACE[theme.font];
  const fonts = (n: string) => `<a:${n}><a:latin typeface="${face}"/><a:ea typeface=""/><a:cs typeface=""/></a:${n}>`;
  const fill3 = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'.repeat(3);
  const themeXml = `${XML}<a:theme xmlns:a="${A}" name="${theme.name}"><a:themeElements><a:clrScheme name="${theme.name}">${clr('dk1', theme.ink)}${clr('lt1', theme.bg)}${clr('dk2', theme.soft)}${clr('lt2', theme.accent2)}${clr('accent1', theme.accent)}${['#E8804D', '#43A860', '#D6A92F', '#E5646A', '#3FA9A5'].map((c, i) => clr(`accent${i + 2}`, c)).join('')}${clr('hlink', theme.accent)}${clr('folHlink', theme.soft)}</a:clrScheme><a:fontScheme name="${theme.name}">${fonts('majorFont')}${fonts('minorFont')}</a:fontScheme><a:fmtScheme name="Office"><a:fillStyleLst>${fill3}</a:fillStyleLst><a:lnStyleLst>${'<a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>'.repeat(3)}</a:lnStyleLst><a:effectStyleLst>${'<a:effectStyle><a:effectLst/></a:effectStyle>'.repeat(3)}</a:effectStyleLst><a:bgFillStyleLst>${fill3}</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>`;
  const map = 'bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"';
  parts.set('ppt/theme/theme1.xml', themeXml);
  parts.set('ppt/slideMasters/slideMaster1.xml', `${XML}<p:sldMaster ${NS}><p:cSld>${bg(theme.bg)}${tree('')}</p:cSld><p:clrMap ${map}/><p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst><p:txStyles><p:titleStyle/><p:bodyStyle/><p:otherStyle/></p:txStyles></p:sldMaster>`);
  parts.set('ppt/slideMasters/_rels/slideMaster1.xml.rels', rels([['rId1', 'slideLayout', '../slideLayouts/slideLayout1.xml'], ['rId2', 'theme', '../theme/theme1.xml']]));
  parts.set('ppt/slideLayouts/slideLayout1.xml', `${XML}<p:sldLayout ${NS} type="blank" preserve="1"><p:cSld name="Blank">${tree('')}</p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>`);
  parts.set('ppt/slideLayouts/_rels/slideLayout1.xml.rels', rels([['rId1', 'slideMaster', '../slideMasters/slideMaster1.xml']]));
  const count = f.pages.length;
  const main: [string, string, string][] = [['rId1', 'slideMaster', 'slideMasters/slideMaster1.xml'], ...f.pages.map((_, i): [string, string, string] => [`rId${i + 2}`, 'slide', `slides/slide${i + 1}.xml`]), [`rId${count + 2}`, 'theme', 'theme/theme1.xml']];
  if (noted) {
    main.push([`rId${count + 3}`, 'notesMaster', 'notesMasters/notesMaster1.xml']);
    parts.set('ppt/theme/theme2.xml', themeXml);
    parts.set('ppt/notesMasters/notesMaster1.xml', `${XML}<p:notesMaster ${NS}><p:cSld>${bg('#ffffff')}${tree(`<p:sp><p:nvSpPr><p:cNvPr id="2" name="Slide"/><p:cNvSpPr><a:spLocks noGrp="1" noRot="1" noChangeAspect="1"/></p:cNvSpPr><p:nvPr><p:ph type="sldImg"/></p:nvPr></p:nvSpPr><p:spPr><a:xfrm><a:off x="685800" y="1143000"/><a:ext cx="5486400" cy="3086100"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:sp><p:sp><p:nvSpPr><p:cNvPr id="3" name="Notes"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="body" idx="1"/></p:nvPr></p:nvSpPr><p:spPr><a:xfrm><a:off x="685800" y="4400550"/><a:ext cx="5486400" cy="3600450"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:endParaRPr lang="en-US"/></a:p></p:txBody></p:sp>`)}</p:cSld><p:clrMap ${map}/></p:notesMaster>`);
    parts.set('ppt/notesMasters/_rels/notesMaster1.xml.rels', rels([['rId1', 'theme', '../theme/theme2.xml']]));
  }
  parts.set('ppt/presentation.xml', `${XML}<p:presentation ${NS}><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>${noted ? `<p:notesMasterIdLst><p:notesMasterId r:id="rId${count + 3}"/></p:notesMasterIdLst>` : ''}<p:sldIdLst>${f.pages.map((_, i) => `<p:sldId id="${256 + i}" r:id="rId${i + 2}"/>`).join('')}</p:sldIdLst><p:sldSz cx="${u(w)}" cy="${u(h)}"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>`);
  parts.set('ppt/_rels/presentation.xml.rels', rels(main));
  parts.set('_rels/.rels', rels([['rId1', 'officeDocument', 'ppt/presentation.xml']]));
  const T = 'application/vnd.openxmlformats-officedocument.presentationml';
  const over = [...parts.keys()].flatMap((k) => {
    const t = k === 'ppt/presentation.xml' ? `${T}.presentation.main+xml` : k.startsWith('ppt/slides/s') ? `${T}.slide+xml` : k.startsWith('ppt/slideMasters/s') ? `${T}.slideMaster+xml` : k.startsWith('ppt/slideLayouts/s') ? `${T}.slideLayout+xml` : k.startsWith('ppt/notesSlides/n') ? `${T}.notesSlide+xml` : k.startsWith('ppt/notesMasters/n') ? `${T}.notesMaster+xml` : k.startsWith('ppt/theme/') ? 'application/vnd.openxmlformats-officedocument.theme+xml' : '';
    return t ? [`<Override PartName="/${k}" ContentType="${t}"/>`] : [];
  });
  const types = `${XML}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>${['png', 'jpeg', 'gif', 'webp'].map((x) => `<Default Extension="${x}" ContentType="image/${x}"/>`).join('')}${over.join('')}</Types>`;
  const all = new Map<string, string | Uint8Array>([['[Content_Types].xml', types], ...parts]);
  const empty = { entries: new Map([...all.keys()].map((k) => [k, { method: 0, packed: 0, at: 0, crc: 0, size: 0, flags: 0 }])), raw: () => new Uint8Array() } as unknown as Zip;
  const bytes = await pack(empty, all);
  return new Blob([bytes as unknown as BlobPart], { type: `${T}.presentation` });
}
