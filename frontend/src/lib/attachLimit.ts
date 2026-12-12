/* How many files one message may carry. Past it the extra files are left out
 * and the person is told, rather than the whole drop being refused. */
export const MAX_ATTACHMENTS = 20;

export function withinAttachLimit<T>(
  incoming: T[],
  alreadyAttached: number,
  max = MAX_ATTACHMENTS,
): { take: T[]; leftOut: number; message: string | null } {
  const room = Math.max(0, max - alreadyAttached);
  const take = incoming.slice(0, room);
  const leftOut = incoming.length - take.length;
  if (leftOut === 0) return { take, leftOut, message: null };
  const message =
    room === 0
      ? `A message can carry up to ${max} files, and this one already has ${alreadyAttached}. Send it first, or remove one.`
      : `A message can carry up to ${max} files. ${take.length} ${take.length === 1 ? 'was' : 'were'} attached and ${leftOut} left out.`;
  return { take, leftOut, message };
}
