/* What was typed into a search box, as the things to look for: `zebra invoice` is both words in any order,
   `"zebra invoice"` exactly that. The backend's rule is the same (primnox2/chat/words.py). */
const TERM = /"([^"]+)"|(\S+)/g;
const plain = (s: string) => s.replace(/[\u201c\u201d]/g, '"');
const flat = (s: string) => s.toLowerCase().replace(/\s+/g, ' ').trim();

export function searchTerms(query: string): string[] {
  const terms = [...plain(query).matchAll(TERM)].map((m) => flat(m[1] ?? m[2]!.replace(/"/g, ''))).filter(Boolean);
  return [...new Set(terms)].slice(0, 8);
}

/** The line as typed. What has these words in this order comes first. */
export const searchPhrase = (query: string): string => flat(plain(query).replace(/"/g, ' '));

/** Whether every word is in `text`. */
export function matcher(query: string): (text: string | undefined) => boolean {
  const terms = searchTerms(query);
  return (text) => {
    if (!text || !terms.length) return false;
    const low = flat(text);
    return terms.every((t) => low.includes(t));
  };
}

/** Where to mark `text`: the whole phrase where it is there, else each word. In order, none overlapping.
 *  Nothing for a text whose length changes when lowercased (İ → i̇): the marks would be on the wrong letters. */
export function marksIn(text: string, query: string): [number, number][] {
  const low = text.toLowerCase();
  const phrase = searchPhrase(query);
  if (!phrase || low.length !== text.length) return [];
  const needles = low.includes(phrase) ? [phrase] : searchTerms(query);
  const found = needles.flatMap((n) => {
    const at: [number, number][] = [];
    for (let i = low.indexOf(n); i !== -1; i = low.indexOf(n, i + n.length)) at.push([i, i + n.length]);
    return at;
  });
  found.sort((a, b) => a[0] - b[0] || b[1] - a[1]);
  return found.filter((m, i) => !found.slice(0, i).some((o) => o[1] > m[0]));
}
