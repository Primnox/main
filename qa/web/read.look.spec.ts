/* A long, ordinary chat photographed from top to bottom, to judge how easily it reads: READ=1 npx playwright test -c look.config.ts
   OUT=before puts the pictures in out/before, to compare. */
import { App, Person, bot, test, wire } from './rig/fixtures';

const LONG = `Yes, you can go freelance on that money, but not this month. You have about five months of costs saved, and six is the safer start.

## What you spend

Your fixed costs come to **₹62,000 a month**. Rent is the largest part, and the only one you can't cut quickly.

| Cost | A month | Can it go down? |
|---|---:|---|
| Rent and electricity | ₹34,000 | Not before the lease ends in June |
| Food | ₹14,000 | Yes, by about a third |
| Insurance | ₹6,500 | No, and it goes up when you leave the group plan |
| Travel and phone | ₹7,500 | Yes |

### What changes when you leave

- **Health insurance.** Your employer's plan ends on your last day. A policy of your own costs about ₹1,500 a month more, and most have a waiting period of 30 days.
- **Tax.** Nobody takes it out for you any more. Put 20% of every payment aside, in an account you don't use for anything else.
  - Advance tax is due in June, September, December and March.
  - Miss one and you pay 1% interest a month on it.
- **Gaps between payments.** Clients pay 30 to 60 days after the invoice, so the first two months bring in little.

## What to do first

1. Ask your two regular clients whether they would sign for three months. That alone covers the rent.
2. Buy the health policy *before* you resign, so that the waiting period runs while you are still covered.
3. Save ₹70,000 more. At your current rate that takes until the end of March.

> If the two clients say no, wait. Everything else in this plan depends on them.

## When I would stop waiting

Resign when you have six months saved **or** two signed contracts, whichever comes first. You can check where you stand with \`savings / 62000\`; anything over 6 is enough. The rules for advance tax are on [the tax department's site](https://www.incometax.gov.in/).`;

const CODE = `The loop copies the list each time it adds a row, so ten times the rows take a hundred times as long. Collect the rows first and build the table once:

\`\`\`python
import pandas as pd

def load(files):
    rows = []
    for name in files:
        part = pd.read_csv(name)          # one file at a time
        part["source"] = name
        rows.append(part)
    return pd.concat(rows, ignore_index=True)
\`\`\`

On your 400 files that should go from about six minutes to a few seconds. Two things to check:

- \`ignore_index=True\` numbers the rows again from 0. Leave it out if you use the old numbers somewhere.
- If a file is empty, \`read_csv\` stops with \`EmptyDataError\`.`;

const script = {
  'Can I afford to go freelance?': bot(LONG),
  'What does the health policy cost again?': bot('About **₹8,000 a month** in total: the ₹6,500 you pay now and roughly ₹1,500 more.'),
  'ok': bot('Good. Ask the two clients first, and tell me what they say.'),
  'Here is what I wrote': bot(`It's clear and polite. I'd change two things: say how long the contract is in the first sentence, and ask for an answer by a date.

Hi Priya,

I'm going full time as a freelancer in April and would like to keep working with you. Would you sign for three months, at the ten days a month we have now?

If you can tell me by the 20th, I'll hold the days for you.

The second version is shorter because she already knows what you do.`),
  'Why is my pandas loop so slow?': bot(CODE),
  'Thanks': bot("You're welcome."),
};
const PASTE = `Here is what I wrote to one of them, is it ok?

Hi Priya, hope you are well. As you may know I have been thinking about my next steps for a while and I have decided that from April I will be working for myself full time. I really enjoyed the work on the two reports and the website and I was wondering if there is any chance that we could continue and maybe make it a bit more regular, for example for a few months, if that is something that would work for you and your team.

The reports are attached again so that you have them in one place, together with the numbers from last year and the two drafts that we did not use in the end because there was no time left before the launch.

I am free on Tuesday and Thursday afternoon if it is easier to talk, and I can come by the office as well.

Let me know what you think!`;
const out = `out/${process.env.OUT ?? 'read'}`;

for (const [name, w, h, tall] of [['desk', 1280, 800, 3600], ['phone', 390, 844, 5200]] as const)
  for (const light of [false, true])
    test(`${name}-${light ? 'light' : 'dark'}`, async ({ browser }) => {
      test.setTimeout(90_000);
      const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, baseURL: 'http://localhost:5480' });
      await wire(ctx);
      const who = new Person(`read${light ? 'l' : 'd'}${name[0]}${Math.random().toString(36).slice(2, 5)}@rig.test`);
      await who.set({ script: { ...script, [PASTE]: script['Here is what I wrote'] } });
      const p = await ctx.newPage();
      const app = new App(p, who);
      await app.signIn();
      if (light) {
        await app.settings('Appearance');
        await p.getByText('Light', { exact: true }).first().click();
        await p.waitForTimeout(500);
      }
      if (process.env.CSS) await p.addStyleTag({ content: process.env.CSS });
      await app.newChat();
      for (const q of ['Can I afford to go freelance?', 'What does the health policy cost again?', 'ok', PASTE, 'Why is my pandas loop so slow?', 'Thanks']) await app.ask(q);
      await p.setViewportSize({ width: w, height: h });
      await p.mouse.move(w - 3, h - 3);
      await p.waitForTimeout(700);
      await p.screenshot({ path: `${out}/${name}-${light ? 'light' : 'dark'}-end.png` });
      await p.setViewportSize({ width: w, height: tall });
      await p.waitForTimeout(700);
      await p.screenshot({ path: `${out}/${name}-${light ? 'light' : 'dark'}-all.png` });
      await ctx.close();
    });
