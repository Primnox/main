/* Showing and downloading a stored file, on desktop and on the web.
 *
 * On desktop api.assetUrl is a real address on the local backend, so an
 * <img>, <iframe> or download link points straight at it. Primnox Web's
 * backend lives inside the page (web/backend.ts): fetch reaches it, but an
 * <img src> or a link can't. There the file is fetched once and shown from a
 * blob: URL, which also keeps the decrypted bytes inside this tab. */
import { createContext, useContext, useEffect, useState, type ImgHTMLAttributes, type MouseEvent } from 'react';
import { API, api } from './crs';
import { IN_BROWSER } from './platform';

/** A URL to show the file at, or undefined while it loads (web) or if it can't. */
export function useAssetUrl(id: string | null | undefined, inline = false): string | undefined {
  const [blobUrl, setBlobUrl] = useState<string>();
  useEffect(() => {
    if (!IN_BROWSER || !id) return;
    let live = true;
    let made: string | undefined;
    setBlobUrl(undefined);
    fetch(api.assetUrl(id, inline))
      .then((r) => (r.ok ? r.blob() : Promise.reject(new Error(String(r.status)))))
      .then((b) => {
        if (!live) return;
        made = URL.createObjectURL(b);
        setBlobUrl(made);
      })
      .catch(() => undefined);
    return () => {
      live = false;
      if (made) URL.revokeObjectURL(made);
    };
  }, [id, inline]);
  if (!id) return undefined;
  return IN_BROWSER ? blobUrl : api.assetUrl(id, inline);
}

/** An <img> of a stored picture. */
export function AssetImage({ assetId, ...rest }: { assetId: string } & ImgHTMLAttributes<HTMLImageElement>) {
  const src = useAssetUrl(assetId, true);
  // eslint-disable-next-line jsx-a11y/alt-text -- alt comes from the caller
  return src ? <img src={src} {...rest} /> : null;
}

/** Save a stored file to the computer. */
export async function downloadAsset(id: string, name: string): Promise<void> {
  const r = await fetch(api.assetUrl(id));
  if (!r.ok) throw new Error(`${name} couldn’t be downloaded.`);
  const url = URL.createObjectURL(await r.blob());
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30_000);
}

/** Props for a download link: a plain href on desktop, a fetch-then-save on the web. */
export function assetLinkProps(id: string, name: string): { href: string; download: string; onClick?: (e: MouseEvent) => void } {
  if (!IN_BROWSER) return { href: api.assetUrl(id), download: name };
  return {
    href: '#',
    download: name,
    onClick: (e) => {
      e.preventDefault();
      void downloadAsset(id, name).catch(() => undefined);
    },
  };
}

/* A deck shows the same picture on its slide and its thumbnail, and turning a slide drew it
   again: one address per picture, let go when another file is opened. */
const taken = { id: '', urls: new Map<number, Promise<string | undefined>>() };

/** The pictures of a file open for editing come from the copy being edited (web/office/edit.ts). */
export const PicturesIn = createContext<{ picture: (ref: number) => Promise<string | undefined>; version: number } | null>(null);

/** Changed by hand on the web, a file keeps its id: its pictures are read again. */
export function forgetPictures(): void {
  taken.id = '';
}

/** A picture inside a deck or a document, by the number its preview gave it. */
export function useInnerPicture(id: string, ref: number | undefined): string | undefined {
  const [url, setUrl] = useState<string>();
  const open = useContext(PicturesIn);
  const version = open?.version;
  useEffect(() => {
    if (!open || ref === undefined) return undefined;
    let live = true;
    void open.picture(ref).then((u) => live && setUrl(u));
    return () => {
      live = false;
    };
  }, [open, version, ref]);
  useEffect(() => {
    if (!IN_BROWSER || open || ref === undefined) return undefined;
    let live = true;
    if (taken.id !== id) {
      for (const u of taken.urls.values()) void u.then((x) => x && URL.revokeObjectURL(x));
      taken.id = id;
      taken.urls = new Map();
    }
    if (!taken.urls.has(ref))
      taken.urls.set(ref, fetch(`${API}/assets/${id}/slide-image/${ref}`).then(async (r) => (r.ok ? URL.createObjectURL(await r.blob()) : undefined)).catch(() => undefined));
    void taken.urls.get(ref)!.then((u) => live && setUrl(u));
    return () => {
      live = false;
    };
  }, [id, ref, open]);
  if (ref === undefined) return undefined;
  return IN_BROWSER || open ? url : `${API}/assets/${id}/slide-image/${ref}`;
}

/** An <img> of one. Kinds a browser can't draw (EMF, TIFF) leave their words, not a broken picture. */
export function InnerPicture({ assetId, pic, ...rest }: { assetId: string; pic: number } & ImgHTMLAttributes<HTMLImageElement>) {
  const src = useInnerPicture(assetId, pic);
  const [broken, setBroken] = useState(false);
  if (broken) return rest.alt ? <span style={{ fontSize: '12px', opacity: 0.6 }}>{rest.alt}</span> : null;
  // eslint-disable-next-line jsx-a11y/alt-text -- alt comes from the caller
  return src ? <img src={src} onError={() => setBroken(true)} {...rest} /> : null;
}
