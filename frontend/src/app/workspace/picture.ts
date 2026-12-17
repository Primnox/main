/* A picture put into a document, a slide or a board, made small enough to live in the file itself:
 * on the web a whole file is at most 200 KB. A PNG keeps its see-through parts when it fits. */
const read = (b: Blob) => new Promise<string>((ok, no) => {
  const r = new FileReader();
  r.onload = () => ok(String(r.result));
  r.onerror = () => no(r.error);
  r.readAsDataURL(b);
});

export async function pictureFor(file: Blob, most = 90_000): Promise<string> {
  if (file.size <= most && /^image\/(png|jpeg|gif|webp)$/.test(file.type)) return read(file);
  const url = URL.createObjectURL(file);
  try {
    const img = new Image();
    img.src = url;
    await img.decode();
    for (const side of [1400, 1000, 700, 480, 320]) {
      const k = Math.min(1, side / Math.max(img.naturalWidth, img.naturalHeight));
      const c = document.createElement('canvas');
      c.width = Math.max(1, Math.round(img.naturalWidth * k));
      c.height = Math.max(1, Math.round(img.naturalHeight * k));
      const g = c.getContext('2d')!;
      g.drawImage(img, 0, 0, c.width, c.height);
      for (const q of [0.82, 0.65]) {
        const out = c.toDataURL('image/webp', q).startsWith('data:image/webp') ? c.toDataURL('image/webp', q) : c.toDataURL('image/jpeg', q);
        if (out.length <= most * 1.37) return out;
      }
    }
    throw new Error('too large');
  } finally {
    URL.revokeObjectURL(url);
  }
}
