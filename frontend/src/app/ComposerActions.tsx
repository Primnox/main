import { useRef } from 'react';
import { Button, Tooltip, makeStyles, tokens } from '@fluentui/react-components';
import { ArrowUpRegular, AttachRegular, StopRegular } from '@fluentui/react-icons';

const useStyles = makeStyles({
  row: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalXS },
  spacer: { flex: 1 },
  hiddenInput: { display: 'none' },
});

/* Deliberately sparse.
 *
 * This row briefly carried Search / Tools / Code / Analyze pills, taken from
 * the reference board. They were removed on purpose: Primnox is meant to work
 * out which capabilities a request needs from the request itself, so making
 * someone press "Analyze" before asking for an analysis contradicts the
 * product. "Analyze this PDF and quiz me" should turn those on by itself.
 *
 * Attach uploads through POST /assets. In an incognito chat it is disabled and
 * says why: an uploaded file is bytes on disk, which is exactly what an
 * incognito conversation promises not to write, and the server refuses it
 * anyway. The reference's microphone is absent — there is no speech capture
 * to wire it to.
 *
 * While a turn is running the send button becomes Stop, because that is the
 * one thing worth doing with it then.
 */
export function ComposerActions({
  canSend,
  onSend,
  onAttach,
  attachDisabledReason,
  running,
  onStop,
}: {
  canSend: boolean;
  onSend: () => void;
  onAttach: (files: File[]) => void;
  /** Set when attaching is not possible; shown as the button's tooltip. */
  attachDisabledReason?: string;
  running: boolean;
  onStop: () => void;
}) {
  const styles = useStyles();
  const inputRef = useRef<HTMLInputElement>(null);

  return (
    <div className={styles.row}>
      <input
        ref={inputRef}
        type="file"
        multiple
        className={styles.hiddenInput}
        onChange={(e) => {
          const files = Array.from(e.target.files ?? []);
          // Cleared so choosing the same file again still fires onChange.
          e.target.value = '';
          if (files.length) onAttach(files);
        }}
      />
      <Tooltip content={attachDisabledReason ?? 'Attach files'} relationship="label">
        <Button
          appearance="subtle"
          shape="circular"
          icon={<AttachRegular />}
          disabledFocusable={!!attachDisabledReason}
          onClick={() => inputRef.current?.click()}
          aria-label="Attach files"
        />
      </Tooltip>

      <div className={styles.spacer} />

      {running && !canSend ? (
        <Tooltip content="Stop" relationship="label">
          <Button appearance="secondary" shape="circular" icon={<StopRegular />} onClick={onStop} aria-label="Stop" />
        </Tooltip>
      ) : (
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
      )}
    </div>
  );
}
