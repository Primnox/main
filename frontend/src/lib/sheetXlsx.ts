/* A Primnox sheet as an Excel workbook: values, formulas, number formats, colours, borders, widths
 * and the rows held at the top. Charts stay behind; the numbers they draw don't. */
import { pack } from '../web/office/pack';
import { letters, place } from '../web/office/sheet';
import type { Zip } from '../web/office/zip';
import { size, worker, type CellLook, type SheetFile } from './sheetDoc';

const esc = (t: string) => t.replace(/[^\t\n\r -퟿-�]/g, '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n';
const NS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main';
const REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships';
const argb = (c: string) => `FF${c.slice(1).toUpperCase()}`;

/** Styles are kept once each and pointed at by number. */
class Book {
  fonts = ['<font><sz val="11"/><name val="Calibri"/></font>'];
  fills = ['<fill><patternFill patternType="none"/></fill>', '<fill><patternFill patternType="gray125"/></fill>'];
  borders = ['<border><left/><right/><top/><bottom/><diagonal/></border>'];
  formats: string[] = [];
  looks = ['<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'];
  private once = (list: string[], x: string) => (list.includes(x) ? list.indexOf(x) : list.push(x) - 1);
  style(l: CellLook | undefined, fmt: string): number {
    if (!l && !fmt) return 0;
    const font = this.once(this.fonts, `<font>${l?.b ? '<b/>' : ''}${l?.i ? '<i/>' : ''}${l?.x ? '<strike/>' : ''}${l?.u ? '<u/>' : ''}<sz val="11"/>${l?.fg ? `<color rgb="${argb(l.fg)}"/>` : ''}<name val="Calibri"/></font>`);
    const fill = l?.bg ? this.once(this.fills, `<fill><patternFill patternType="solid"><fgColor rgb="${argb(l.bg)}"/><bgColor indexed="64"/></patternFill></fill>`) : 0;
    const side = (k: string, name: string) => (l?.bd?.includes(k) ? `<${name} style="thin"><color auto="1"/></${name}>` : `<${name}/>`);
    const border = l?.bd ? this.once(this.borders, `<border>${side('l', 'left')}${side('r', 'right')}${side('t', 'top')}${side('b', 'bottom')}<diagonal/></border>`) : 0;
    const num = fmt ? 164 + this.once(this.formats, fmt) : 0;
    const align = l?.a ? `<alignment horizontal="${{ l: 'left', c: 'center', r: 'right' }[l.a]}"/>` : '';
    return this.once(this.looks, `<xf numFmtId="${num}" fontId="${font}" fillId="${fill}" borderId="${border}" xfId="0"${num ? ' applyNumberFormat="1"' : ''}${font ? ' applyFont="1"' : ''}${fill ? ' applyFill="1"' : ''}${border ? ' applyBorder="1"' : ''}${align ? ` applyAlignment="1">${align}</xf>` : '/>'}`);
  }
}

export async function sheetAsXlsx(f: SheetFile): Promise<Blob> {
  const book = new Book();
  const w = worker(f);
  const parts = new Map<string, string>();
  f.sheets.forEach((p, n) => {
    const rows = new Map<number, [number, string][]>();
    const lists: string[] = [];
    for (const [ref, cell] of Object.entries(p.cells)) {
      const [r, c] = place(ref);
      const v = w.value(p.name, r, c);
      const formula = cell.t?.startsWith('=') && cell.t.length > 1 ? cell.t.slice(1) : '';
      const st = book.style(cell.s, w.format(p.name, r, c));
      const s = st ? ` s="${st}"` : '';
      const fx = formula ? `<f>${esc(formula)}</f>` : '';
      let xml = `<c r="${ref}"${s}/>`;
      if (typeof v === 'number') xml = `<c r="${ref}"${s}>${fx}<v>${v}</v></c>`;
      else if (typeof v === 'boolean') xml = `<c r="${ref}"${s} t="b">${fx}<v>${v ? 1 : 0}</v></c>`;
      else if (typeof v === 'string' && formula) xml = `<c r="${ref}"${s} t="str">${fx}<v>${esc(v)}</v></c>`;
      else if (typeof v === 'string') xml = `<c r="${ref}"${s} t="inlineStr"><is><t${/^\s|\s$|\n/.test(v) ? ' xml:space="preserve"' : ''}>${esc(v)}</t></is></c>`;
      // One Primnox couldn't work out goes as it was written: Excel may know better.
      else if (formula) xml = `<c r="${ref}"${s}>${fx}</c>`;
      rows.set(r, [...(rows.get(r) ?? []), [c, xml]]);
      if (cell.k === 'list' && cell.o?.length) lists.push(`<dataValidation type="list" allowBlank="1" showErrorMessage="0" sqref="${ref}"><formula1>"${esc(cell.o.map((x) => x.replace(/[",]/g, ' ')).join(',')).slice(0, 255)}"</formula1></dataValidation>`);
    }
    const [h, wide] = size(p);
    const cols = Object.entries(p.w ?? {}).map(([c, px]) => [Number(c), px] as const).sort((a, b) => a[0] - b[0]);
    parts.set(`xl/worksheets/sheet${n + 1}.xml`, `${XML}<worksheet xmlns="${NS}"><dimension ref="A1:${letters(Math.max(1, wide))}${Math.max(1, h)}"/><sheetViews><sheetView workbookViewId="0"${n ? '' : ' tabSelected="1"'}>${p.freeze ? `<pane ySplit="${p.freeze}" topLeftCell="A${p.freeze + 1}" activePane="bottomLeft" state="frozen"/>` : ''}</sheetView></sheetViews><sheetFormatPr defaultRowHeight="15"/>${cols.length ? `<cols>${cols.map(([c, px]) => `<col min="${c}" max="${c}" width="${(px / 7.4).toFixed(2)}" customWidth="1"/>`).join('')}</cols>` : ''}<sheetData>${[...rows].sort((a, b) => a[0] - b[0]).map(([r, cells]) => `<row r="${r}">${cells.sort((a, b) => a[0] - b[0]).map((x) => x[1]).join('')}</row>`).join('')}</sheetData>${lists.length ? `<dataValidations count="${lists.length}">${lists.join('')}</dataValidations>` : ''}</worksheet>`);
  });
  const sheets = f.sheets.map((p, n) => `<sheet name="${esc(p.name)}" sheetId="${n + 1}" r:id="rId${n + 1}"/>`).join('');
  parts.set('xl/workbook.xml', `${XML}<workbook xmlns="${NS}" xmlns:r="${REL}"><sheets>${sheets}</sheets><calcPr calcId="0" fullCalcOnLoad="1"/></workbook>`);
  parts.set('xl/_rels/workbook.xml.rels', `${XML}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">${f.sheets.map((_, n) => `<Relationship Id="rId${n + 1}" Type="${REL}/worksheet" Target="worksheets/sheet${n + 1}.xml"/>`).join('')}<Relationship Id="rId${f.sheets.length + 1}" Type="${REL}/styles" Target="styles.xml"/></Relationships>`);
  const list = (name: string, x: string[]) => `<${name} count="${x.length}">${x.join('')}</${name}>`;
  parts.set('xl/styles.xml', `${XML}<styleSheet xmlns="${NS}">${book.formats.length ? list('numFmts', book.formats.map((x, i) => `<numFmt numFmtId="${164 + i}" formatCode="${esc(x)}"/>`)) : ''}${list('fonts', book.fonts)}${list('fills', book.fills)}${list('borders', book.borders)}<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>${list('cellXfs', book.looks)}<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>`);
  parts.set('_rels/.rels', `${XML}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="${REL}/officeDocument" Target="xl/workbook.xml"/></Relationships>`);
  const type = 'application/vnd.openxmlformats-officedocument.spreadsheetml';
  const types = `${XML}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="${type}.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="${type}.styles+xml"/>${f.sheets.map((_, n) => `<Override PartName="/xl/worksheets/sheet${n + 1}.xml" ContentType="${type}.worksheet+xml"/>`).join('')}</Types>`;
  const all = new Map([['[Content_Types].xml', types], ...parts]);
  // The zip writer changes an existing file; here every part is new.
  const empty = { entries: new Map([...all.keys()].map((k) => [k, { method: 0, packed: 0, at: 0, crc: 0, size: 0, flags: 0 }])), raw: () => new Uint8Array() } as unknown as Zip;
  const bytes = await pack(empty, all);
  return new Blob([bytes as unknown as BlobPart], { type: `${type}.sheet` });
}
