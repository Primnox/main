import { expect, it } from 'vitest';
import { toYou } from '../src/app/memoryWords';

it('says it to the person, where the words are sure', () => {
  for (const [kept, said] of [
    ['The user drinks filter coffee with no sugar', 'You drink filter coffee with no sugar'],
    ['The user never eats mushrooms', 'You never eat mushrooms'],
    ['The user is allergic to nuts', 'You are allergic to nuts'],
    ["The user doesn't like early meetings", "You don't like early meetings"],
    ['The user studies law', 'You study law'],
    ['The user watches cricket', 'You watch cricket'],
    ['The user no longer runs the shop', 'You no longer run the shop'],
    ['The user’s sister is Meera', 'Your sister is Meera'],
    ['Ravi runs the Tuesday market with the user', 'Ravi runs the Tuesday market with you'],
    ['Reply shortly when the user asks for code', 'Reply shortly when you ask for code'],
    ['Prefers tea. The user has two cats.', 'Prefers tea. You have two cats.'],
  ]) expect(toYou(kept), kept).toBe(said);
});

it('leaves what it cannot be sure of, and everything that is not about "the user"', () => {
  for (const t of ['The user likes their coffee black', 'The user studies law and teaches at night', 'The user has a shop and is closed on Sundays', 'Closed on Sundays', 'You run a bakery', 'उपयोगकर्ता चाय पीता है', 'User interface tests run at night']) expect(toYou(t)).toBe(t);
});
