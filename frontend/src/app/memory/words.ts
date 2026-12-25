/** A category as a label: the backend's keys are lower-case words
 *  ("personal", "work", "project", "session"). */
export const categoryLabel = (c: string) => (c ? c.charAt(0).toUpperCase() + c.slice(1).replace(/_/g, ' ') : c);

const PROVENANCE_LABEL: Record<string, string> = {
  explicit: 'You told me',
  inferred_chat: 'From a chat',
  imported: 'Brought in from elsewhere',
  learned_in_study: 'From a lesson',
};
export const cameFrom = (provenance: string) => PROVENANCE_LABEL[provenance] ?? provenance;
export const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' });
