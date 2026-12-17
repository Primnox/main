/* The daily limit on a person's own key, and replies lost on the way. */
import { App, Person, expect, test } from '../rig/fixtures';

const OWN = { name: 'My key', base_url: 'https://openrouter.ai/api/v1', api_type: 'openai', model: 'deepseek/deepseek-v4.1-flash' };
async function ownKey(app: App, who: Person) {
  const { id } = await who.state();
  await app.page.evaluate(
    async ([row, key]) => {
      const at = 'https://backend.primnox.invalid/models';
      const post = (url: string, body?: unknown) => fetch(url, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body ?? {}) });
      await post(at, { ...row, api_key: key });
      await post(`${at}/${encodeURIComponent(row.name)}/activate`);
    },
    [OWN, `sk-or-${id}`] as const,
  );
}

test('SPEND-1 stops at the daily limit, says so, and goes on when allowed @phone', async ({ app, person }) => {
  await ownKey(app, person);
  await app.ask('first [[cost:0.2]]');
  await app.ask('second [[cost:0.2]]');
  await app.send('third [[cost:0.01]]');
  await expect(app.page.getByText('Stopped at your daily limit.')).toBeVisible();
  expect((await person.state()).completions).toHaveLength(2);
  await app.page.screenshot({ path: `out/spend/${test.info().project.name}-stopped.png` });
  await app.page.getByRole('button', { name: 'Allow $0.25 more today' }).click();
  await expect(app.page.getByText('Reply to: third')).toBeVisible();
  expect(app.errors.filter((e) => e.startsWith('pageerror'))).toEqual([]);
});

test('SPEND-2 the limit is in Settings, and kept', async ({ app, person }) => {
  await ownKey(app, person);
  await app.ask('first [[cost:0.12]]');
  await app.settings('Models');
  const box = app.page.getByRole('textbox', { name: 'Daily limit in dollars' });
  await expect(box).toHaveValue('0.25');
  await expect(app.page.getByText('$0.12', { exact: true })).toBeVisible();
  await expect(app.page.getByText('Stronger model for hard questions')).toHaveCount(0);
  await box.scrollIntoViewIfNeeded();
  await app.page.screenshot({ path: 'out/spend/settings.png' });
  await box.fill('0.1');
  await box.press('Enter');
  await expect(app.page.getByText('of $0.10')).toBeVisible();
  await app.saved();
  await app.page.reload();
  await app.newChat();
  await app.send('more');
  await expect(app.page.getByText('Stopped at your daily limit.')).toBeVisible();
});

test('SPEND-3 a reply lost on the way is asked for again, from someone else', async ({ app, person }) => {
  await ownKey(app, person);
  await app.ask('[[lost]] where is it?');
  await expect(app.page.getByText('Reply to: [[lost]]')).toBeVisible();
  const { completions } = await person.state();
  expect(completions.map((c) => (c.provider as { ignore: string[] }).ignore[0])).toEqual(['relace', 'blank-co']);
});
