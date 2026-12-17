/* A file's comments and suggested changes: read when the file opens, kept as they change. */
import { useCallback, useEffect, useRef, useState } from 'react';
import { api, errorText } from '../../lib/crs';
import { readProposal, readRemarks, type Proposal, type Remark } from '../../lib/remarks';

const NOTES = 'pnx.remarks';
const PUT = 'pnx.proposal';

export function useRemarks(id: string | null, onTrouble: (why: string) => void) {
  const [remarks, setRemarks] = useState<Remark[]>([]);
  const [proposal, setProposal] = useState<Proposal | null>(null);
  const [ready, setReady] = useState(false);
  const data = useRef<Record<string, string>>({});
  const now = useRef({ id, remarks, proposal, line: Promise.resolve() });
  now.current.id = id;

  useEffect(() => {
    let on = true;
    setReady(false);
    const take = (d: Record<string, string>) => {
      data.current = d;
      now.current.remarks = readRemarks(d[NOTES]);
      now.current.proposal = readProposal(d[PUT]);
      setRemarks(now.current.remarks);
      setProposal(now.current.proposal);
    };
    take({});
    if (!id) return;
    api.artifactData(id).then((r) => {
      if (!on) return;
      take(r.data ?? {});
      setReady(true);
    }, () => on && onTrouble('The comments on this file could not be read. Open it again to try once more.'));
    return () => { on = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only another file reads again
  }, [id]);

  /** One after another, or an older save could land on a newer one. */
  const put = useCallback((key: string, value: string | null) => {
    const { id: to } = now.current;
    // Not before they are read: an empty list written then would take the place of what is there.
    if (!to || !ready) return Promise.resolve();
    const next = { ...data.current };
    if (value === null) delete next[key]; else next[key] = value;
    data.current = next;
    now.current.line = now.current.line.then(() => api.putArtifactData(to, next)).then(() => undefined, (e) => onTrouble(errorText(e, 'That could not be saved. Try again in a moment.')));
    return now.current.line;
  }, [onTrouble, ready]);

  const change = useCallback((go: (list: Remark[]) => Remark[]) => {
    const list = go(now.current.remarks);
    now.current.remarks = list;
    setRemarks(list);
    void put(NOTES, list.length ? JSON.stringify(list) : null);
  }, [put]);
  const propose = useCallback((p: Proposal | null) => {
    const kept = p && p.base !== p.text ? p : null;
    now.current.proposal = kept;
    setProposal(kept);
    return put(PUT, kept ? JSON.stringify(kept) : null);
  }, [put]);

  return { remarks, proposal, ready, change, propose, /** As it is this moment, not as it was drawn. */ latest: () => now.current.proposal };
}
