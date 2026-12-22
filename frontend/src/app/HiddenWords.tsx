/* Your own words, with an ink bar over each one the model never saw.
 *
 * A bar is a claim, so it is drawn only where the backend says something was replaced in what was
 * really sent (privacy.hidden: positions, never a search for the value here). It slides on as that is
 * told. Point at it, or press it, and it sinks to a line: the words are yours, and were always there. They
 * stay in the page, so copying, finding and a screen reader work as before. */
import { useRef, useState, type CSSProperties, type KeyboardEvent, type ReactNode } from 'react';
import { Tooltip } from '@fluentui/react-components';
import type { HiddenSpan } from '@primnox/ui';

const KINDS: [RegExp, string][] = [
  [/^(FIRST|LAST|MIDDLE|USER|ACCOUNT)NAME$/, 'A name'],
  [/^EMAIL$/, 'An email address'],
  [/^PHONE/, 'A phone number'],
  [/^(CITY|STATE|COUNTY|STREET|ZIPCODE|BUILDINGNUMBER|SECONDARYADDRESS|NEARBYGPSCOORDINATE)$/, 'A place'],
  [/^(CREDITCARD|IBAN|BIC|ACCOUNTNUMBER|MASKEDNUMBER|AMOUNT|BITCOIN|ETHEREUM|LITECOIN)/, 'A money detail'],
  [/^(PASSWORD|PIN|API_KEY|SECRET|TOKEN)/, 'A secret'],
  [/^(DATE|DOB|AGE)$/, 'A date or an age'],
  [/^(IP|IPV4|IPV6|MAC|URL|USERAGENT)$/, 'A web or network address'],
  [/^(COMPANYNAME|JOB)/, 'A detail about work'],
];
export const kindOf = (label: string): string => KINDS.find(([re]) => re.test(label))?.[1] ?? 'A private detail';

/** The parts in order, none over another and none outside the words. */
export function tidy(spans: readonly HiddenSpan[], length: number): HiddenSpan[] {
  let from = 0;
  return [...spans]
    .sort((a, b) => a.start - b.start)
    .filter((s) => {
      const fits = Number.isInteger(s.start) && Number.isInteger(s.end) && s.start >= from && s.end > s.start && s.end <= length;
      if (fits) from = s.end;
      return fits;
    });
}

function Bar({ words, span, nth, slides }: { words: string; span: HiddenSpan; nth: number; slides: boolean }) {
  const [off, setOff] = useState(false);
  const sent = span.placeholder.replace(/§/g, '');
  const flip = () => setOff((o) => !o);
  return (
    <Tooltip content={`${kindOf(span.label)}, kept on this device. The model saw ${sent} instead.`} relationship="description">
      {/* Not a <button>: a long address has to wrap with the words around it. */}
      <span
        role="button"
        tabIndex={0}
        aria-pressed={off}
        className="pnx-hid"
        data-slides={slides || undefined}
        style={{ '--n': nth } as CSSProperties}
        onClick={flip}
        onKeyDown={(e: KeyboardEvent) => {
          if (e.key !== 'Enter' && e.key !== ' ') return;
          e.preventDefault();
          flip();
        }}
      >
        {words}
      </span>
    </Tooltip>
  );
}

export function HiddenWords({ text, hidden }: { text: string; hidden?: readonly HiddenSpan[] }) {
  // A chat opened again has its bars on already; they only slide on when it has just been told.
  const [there] = useState(() => !!hidden?.length);
  const slid = useRef(there);
  if (!hidden?.length) return <>{text}</>;
  const out: ReactNode[] = [];
  let at = 0;
  tidy(hidden, text.length).forEach((s, i) => {
    out.push(text.slice(at, s.start), <Bar key={s.start} words={text.slice(s.start, s.end)} span={s} nth={i} slides={!slid.current} />);
    at = s.end;
  });
  return <>{out}{text.slice(at)}</>;
}
