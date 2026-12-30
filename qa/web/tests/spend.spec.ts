/* A person's own key: no limit on it, and replies lost on the way. */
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

/* There was one, $0.25 a day, until 2026-12-28: the owner took it out, with its setting and the counting. */
test('SPEND-1 a person’s own key has no daily limit, in a chat or in Settings @phone', async ({ app, person }) => {
  await ownKey(app, person);
  await app.ask('first [[cost:0.2]]');
  await app.ask('second [[cost:0.2]]');
  await app.ask('third [[cost:0.01]]');
  await expect(app.page.getByText('Reply to: third')).toBeVisible();
  expect((await person.state()).completions).toHaveLength(3);
  await expect(app.page.getByText(/daily limit/i)).toHaveCount(0);
  await app.settings('Models');
  await expect(app.page.getByText(/daily limit/i)).toHaveCount(0);
  expect(app.errors.filter((e) => e.startsWith('pageerror'))).toEqual([]);
});

test('SPEND-3 a reply lost on the way is asked for again, from someone else', async ({ app, person }) => {
  await ownKey(app, person);
  await app.ask('[[lost]] where is it?');
  await expect(app.page.getByText('Reply to: [[lost]]')).toBeVisible();
  const { completions } = await person.state();
  expect(completions.map((c) => (c.provider as { ignore: string[] }).ignore[0])).toEqual(['relace', 'blank-co']);
});
