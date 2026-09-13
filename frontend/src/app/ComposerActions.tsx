import { Button, Tooltip, makeStyles, tokens } from '@fluentui/react-components';
import { AddRegular, ArrowUpRegular, AttachRegular } from '@fluentui/react-icons';

const useStyles = makeStyles({
  row: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalXS },
  spacer: { flex: 1 },
});

/* Deliberately sparse.
 *
 * This row briefly carried Search / Tools / Code / Analyze pills, taken from
 * the reference board. They were removed on purpose: Primnox is meant to work
 * out which capabilities a request needs from the request itself, so making
 * someone press "Analyze" before asking for an analysis contradicts the
 * product. "Analyze this PDF and quiz me" should turn those on by itself.
 *
 * The commands still exist — "/" in the composer opens the palette — but they
 * are a shortcut for people who want one, not a toll gate on the way in.
 *
 * Attach is disabled rather than absent: lib/crs.ts has no upload endpoint, so
 * a working-looking picker would swallow the file. The reference's microphone
 * is absent entirely, since there is no speech capture to wire it to.
 */
export function ComposerActions({
  canSend,
  onSend,
}: {
  canSend: boolean;
  onSend: () => void;
}) {
  const styles = useStyles();

  return (
    <div className={styles.row}>
      <Tooltip content="Attachments aren't available yet" relationship="label">
        <Button appearance="subtle" shape="circular" icon={<AddRegular />} disabled aria-label="Add" />
      </Tooltip>
      <Tooltip content="Attachments aren't available yet" relationship="label">
        <Button appearance="subtle" shape="circular" icon={<AttachRegular />} disabled aria-label="Attach a file" />
      </Tooltip>

      <div className={styles.spacer} />

      <Tooltip content="Send" relationship="label">
        <Button
          appearance="primary"
          shape="circular"
          icon={<ArrowUpRegular />}
          disabled={!canSend}
          onClick={onSend}
          aria-label="Send message"
        />
      </Tooltip>
    </div>
  );
}
