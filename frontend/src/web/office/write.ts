/** Why a change wasn't made, in words for the person making it. */
export class Refused extends Error {}

export const XML = 'http://www.w3.org/XML/1998/namespace';

/** A new element in the same language (and with the same prefix) as one beside it. */
export function make(like: Element, name: string): Element {
  return like.ownerDocument.createElementNS(like.namespaceURI, like.prefix ? `${like.prefix}:${name}` : name);
}
