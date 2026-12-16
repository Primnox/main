import { useState } from 'react';
import { Checkbox, Input, Switch, Text } from '@fluentui/react-components';
import { Section, useSettingsStyles } from './shared';
import { DEFAULT_WELLBEING, minutesOf, readWellbeing, writeWellbeing, type Wellbeing } from '../wellbeing';

const DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

/* Break reminders and quiet hours. They only remind: nothing here locks anyone out. */
export function WellbeingSection() {
  const s = useSettingsStyles();
  const [w, setW] = useState<Wellbeing>(readWellbeing);
  const save = (next: Wellbeing) => {
    setW(next);
    writeWellbeing(next);
  };
  const breakOn = w.breakMinutes > 0;
  const badWindow = minutesOf(w.quietStart) === minutesOf(w.quietEnd);

  return (
    <>
      <Section
        title="Break reminders"
        lead="A gentle note after you have been using Primnox for a while. It never stops anything, and you can snooze or dismiss it."
        control={
          <Switch
            checked={breakOn}
            aria-label="Remind me to take a break"
            onChange={(_, d) => save({ ...w, breakMinutes: d.checked ? 60 : 0 })}
          />
        }
      >
        {breakOn && (
          <div className={s.row}>
            <Text>Remind me after (minutes)</Text>
            <Input
              type="number"
              aria-label="Minutes of use before a break reminder"
              min={5}
              max={600}
              value={String(w.breakMinutes)}
              onChange={(_, d) => {
                const n = Math.round(Number(d.value));
                if (Number.isFinite(n) && n >= 5 && n <= 600) save({ ...w, breakMinutes: n });
              }}
              style={{ width: 96 }}
            />
          </div>
        )}
      </Section>
      <Section
        title="Quiet hours"
        lead="Pick the hours you would rather not be working. Primnox shows one reminder when they begin, with a Continue button."
        control={
          <Switch
            checked={w.quietOn}
            aria-label="Turn on quiet hours"
            onChange={(_, d) => save({ ...w, quietOn: d.checked })}
          />
        }
      >
        {w.quietOn && (
          <>
            <div className={s.row} style={{ justifyContent: 'flex-start', flexWrap: 'wrap' }}>
              <Text>From</Text>
              <Input
                type="time"
                aria-label="Quiet hours start"
                value={w.quietStart}
                onChange={(_, d) => minutesOf(d.value) !== null && save({ ...w, quietStart: d.value })}
              />
              <Text>To</Text>
              <Input
                type="time"
                aria-label="Quiet hours end"
                value={w.quietEnd}
                onChange={(_, d) => minutesOf(d.value) !== null && save({ ...w, quietEnd: d.value })}
              />
            </div>
            {badWindow && <Text className={s.warn}>Start and end are the same, so there are no quiet hours.</Text>}
            <div className={s.row} style={{ justifyContent: 'flex-start', flexWrap: 'wrap', gap: 4 }} role="group" aria-label="Quiet hours days">
              {DAYS.map((name, day) => (
                <Checkbox
                  key={name}
                  label={name}
                  checked={w.quietDays.includes(day)}
                  onChange={(_, d) =>
                    save({
                      ...w,
                      quietDays: d.checked ? [...w.quietDays, day].sort() : w.quietDays.filter((x) => x !== day),
                    })
                  }
                />
              ))}
            </div>
            <Text className={s.sub}>
              A window that runs past midnight counts as the day it starts on. The default is {DEFAULT_WELLBEING.quietStart} to {DEFAULT_WELLBEING.quietEnd}.
            </Text>
          </>
        )}
      </Section>
    </>
  );
}
