/* Showing and downloading a stored file, on desktop and on the web.
 *
 * On desktop api.assetUrl is a real address on the local backend, so an
 * <img>, <iframe> or download link points straight at it. Primnox Web's
 * backend lives inside the page (web/backend.ts): fetch reaches it, but an
 * <img src> or a link can't. There the file is fetched once and shown from a
 * blob: URL, which also keeps the decrypted bytes inside this tab. */
import { useEffect, useState, type ImgHTMLAttributes, type MouseEvent } from 'react';
import { api } from './crs';
import { IS_WEB } from './platform';

/** A URL to show the file at, or undefined while it loads (web) or if it can't. */
export function useAssetUrl(id: string | null | undefined, inline = false): string | undefined {
  const [blobUrl, setBlobUrl] = useState<string>();
  useEffect(() => {
    if (!IS_WEB || !id) return;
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
  return IS_WEB ? blobUrl : api.assetUrl(id, inline);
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
  if (!IS_WEB) return { href: api.assetUrl(id), download: name };
  return {
    href: '#',
    download: name,
    onClick: (e) => {
      e.preventDefault();
      void downloadAsset(id, name).catch(() => undefined);
    },
  };
}
