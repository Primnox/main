/* An SVG drawn to a PNG, for "Copy as image". The SVG is loaded through an
 * <img>, which runs no script and fetches nothing it references, then painted
 * on a canvas at 2x so it stays sharp when pasted. */

export function svgSize(svg: string): { width: number; height: number } {
  const doc = new DOMParser().parseFromString(svg, 'image/svg+xml');
  const root = doc.documentElement;
  const vb = (root.getAttribute('viewBox') ?? '').split(/[\s,]+/).map(Number);
  if (vb.length === 4 && vb[2] > 0 && vb[3] > 0) return { width: vb[2], height: vb[3] };
  const w = parseFloat(root.getAttribute('width') ?? '');
  const h = parseFloat(root.getAttribute('height') ?? '');
  return { width: w > 0 ? w : 800, height: h > 0 ? h : 600 };
}

/** Caps the long side so a huge diagram cannot ask for an unbounded canvas. */
export const MAX_SIDE = 4096;

export function pngScale(width: number, height: number, wanted = 2): number {
  return Math.max(0.1, Math.min(wanted, MAX_SIDE / Math.max(width, height)));
}

export async function svgToPng(svg: string, background: string): Promise<Blob> {
  const { width, height } = svgSize(svg);
  const scale = pngScale(width, height);
  const img = new Image();
  img.decoding = 'async';
  const url = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
  await new Promise<void>((resolve, reject) => {
    img.onload = () => resolve();
    img.onerror = () => reject(new Error('The diagram could not be drawn as an image.'));
    img.src = url;
  });
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(width * scale);
  canvas.height = Math.round(height * scale);
  const ctx = canvas.getContext('2d');
  if (!ctx) throw new Error('This window cannot draw images.');
  ctx.fillStyle = background;
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
  return new Promise<Blob>((resolve, reject) =>
    canvas.toBlob((b) => (b ? resolve(b) : reject(new Error('The image could not be made.'))), 'image/png'),
  );
}
