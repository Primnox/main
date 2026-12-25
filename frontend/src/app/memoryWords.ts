/* What is remembered is written for the model, about "the user". Read by that person it says "The user drinks filter
 * coffee" of somebody sitting right there. Here it says "You drink filter coffee". Only for reading: what is kept, and
 * what Change opens, stays as it is. Words it isn't sure of are left alone, since a wrong "you" says a wrong thing. */
const ODD: Record<string, string> = { is: 'are', was: 'were', has: 'have', does: 'do', goes: 'go', "isn't": "aren't", "wasn't": "weren't", "hasn't": "haven't", "doesn't": "don't" };
const BETWEEN = new Set('never always usually really often also still sometimes rarely currently recently now only just generally typically mostly no longer'.split(' '));
/** Ends in s and is no verb, or is the same for both. */
const NOT_VERB = /(ss|us|'s|ous|ics)$|^(this|its|as|yes|always|perhaps|besides|parents|friends|kids|children)$/;

function verb(word: string): string | null {
  const w = word.toLowerCase().replace('’', "'");
  if (ODD[w]) return ODD[w];
  if (!/^[a-z]+s$/.test(w) || w.length < 4 || NOT_VERB.test(w)) return null;
  if (/[^aeiou]ies$/.test(w)) return w.length === 4 ? w.slice(0, -1) : `${w.slice(0, -3)}y`;
  if (/(ss|sh|ch|x|zz)es$/.test(w)) return w.slice(0, -2);
  return w.slice(0, -1);
}

export function toYou(text: string): string {
  if (!/\bthe user\b/i.test(text)) return text;
  // "The user likes their coffee black": whose coffee it is can't be told from the words, so it is left as it is.
  if (/^\s*the user\b(?!['’]s)/i.test(text) && /\b(they|their|theirs|them|he|she|his|her|hers|him|themsel(?:f|ves)|himself|herself)\b/i.test(text)) return text;
  // "The user studies law and teaches at night": the second verb would have to change too, and "cats and dogs" looks the same.
  if (/^\s*the user\b(?!['’]s)[^.!?]*\b(and|but|or|then)\s+(\w+ly\s+|never\s+|also\s+|still\s+)?(is|has|was|does|\w{3,}s)\b/i.test(text)) return text;
  return text.replace(/(^|[.!?]\s+|\b(?:when|that|because|if|since|and|but|while|where|who|what|whether)\s+|)\b(the user)(['’]s)?\b((?:\s+[\w’']+){0,3})/gi, (_all, before: string, _user, own: string | undefined, after: string, at: number) => {
    const begins = at === 0 || /[.!?]\s+$/.test(before);
    const you = own ? (begins ? 'Your' : 'your') : begins ? 'You' : 'you';
    if (own || (!before && at !== 0)) return `${before}${you}${after}`;
    const words = after.match(/\s+[\w’']+/g) ?? [];
    for (let i = 0; i < words.length; i++) {
      const w = words[i].trim();
      if (BETWEEN.has(w.toLowerCase())) continue;
      const said = verb(w);
      if (said) words[i] = words[i].replace(w, said);
      break;
    }
    return `${before}${you}${words.join('')}`;
  });
}
