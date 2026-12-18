import { useEffect, useState } from "react";
import {
  Body1,
  Button,
  Caption1,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  Field,
  Input,
  makeStyles,
  tokens,
} from "@fluentui/react-components";
import { DeskTitle } from "../desk/DeskTitle";
import { Dialog } from "../Dialog";
import { api } from "../../lib/crs";
import { codeError } from "./errors";

/* The project's check after changes (backend coding/checks.py): Aider's
 * lint-and-fix loop. Set per folder; offered from the commands the project
 * already has (package.json scripts, ruff, pytest, cargo, go). */

const useStyles = makeStyles({
  lead: {
    display: "block",
    color: tokens.colorNeutralForeground2,
    marginBottom: tokens.spacingVerticalM,
  },
  input: { fontFamily: tokens.fontFamilyMonospace },
  chips: {
    display: "flex",
    flexWrap: "wrap",
    gap: "6px",
    marginTop: tokens.spacingVerticalS,
  },
  chip: {
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase200,
  },
  error: {
    display: "block",
    color: tokens.colorPaletteRedForeground1,
    marginTop: tokens.spacingVerticalS,
  },
});

export function CheckDialog({
  sessionId,
  open,
  onClose,
  onSaved,
}: {
  sessionId: string;
  open: boolean;
  onClose: () => void;
  onSaved?: (command: string | null) => void;
}) {
  const s = useStyles();
  const [current, setCurrent] = useState<string | null>(null);
  const [value, setValue] = useState("");
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!open) return;
    setError(null);
    api
      .codeCheck(sessionId)
      .then((r) => {
        setCurrent(r.command);
        setValue(r.command ?? r.suggestions[0] ?? "");
        setSuggestions(r.suggestions);
      })
      .catch((e) => setError(codeError(e)));
  }, [open, sessionId]);

  const save = async (command: string) => {
    setBusy(true);
    setError(null);
    try {
      const r = await api.codeSetCheck(sessionId, command);
      onSaved?.(r.command);
      onClose();
    } catch (e) {
      setError(codeError(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface className="pnx-window">
        <DialogBody>
          <DeskTitle small hue={0} drawn={4}>Check after changes</DeskTitle>
          <DialogContent>
            <Body1 className={s.lead}>
              When Primnox has changed files and is about to finish, it runs
              this. If it fails, Primnox fixes what broke, or tells you plainly
              what still fails. It runs without asking, for every session in
              this folder.
            </Body1>
            <Field label="Command">
              <Input
                className={s.input}
                value={value}
                placeholder="npm run lint"
                onChange={(_, d) => setValue(d.value)}
                onKeyDown={(e) => {
                  // Not twice while saving, and not on the Enter that picks a word in an IME.
                  if (e.key === "Enter" && value.trim() && !busy && !e.nativeEvent.isComposing) void save(value);
                }}
              />
            </Field>
            {suggestions.length > 0 && (
              <div className={s.chips} role="group" aria-label="This project already has">
                {suggestions.map((c) => (
                  <Button
                    key={c}
                    size="small"
                    shape="circular"
                    className={s.chip}
                    onClick={() => setValue(c)}
                  >
                    {c}
                  </Button>
                ))}
              </div>
            )}
            {error && (
              <Caption1 role="alert" className={s.error}>
                {error}
              </Caption1>
            )}
          </DialogContent>
          <DialogActions>
            {current && (
              <Button
                appearance="subtle"
                disabled={busy}
                onClick={() => void save("")}
              >
                Turn off
              </Button>
            )}
            <Button appearance="secondary" onClick={onClose}>
              Cancel
            </Button>
            <Button
              appearance="primary"
              disabled={busy || !value.trim()}
              onClick={() => void save(value)}
            >
              Save
            </Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}
