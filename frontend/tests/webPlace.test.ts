/* Primnox Web's addresses: every screen has one, and each reads back as itself. */
import { describe, expect, it } from 'vitest';
import { hashToPlace, placeToHash, type Place } from '../src/web/place';

const at = (p: Partial<Place>): Place => ({ view: 'chats', chat: null, settings: null, ...p });

describe('addresses', () => {
  it('round-trips a chat, a screen, settings and a blank chat', () => {
    for (const p of [at({}), at({ chat: 'conv_1a-2b' }), at({ view: 'library' }), at({ settings: 'Privacy & Security' })]) expect(hashToPlace(placeToHash(p))).toEqual(p);
  });
  it('leaves sign-in tokens and nonsense alone', () => {
    for (const h of ['#access_token=abc&type=recovery', '#error=access_denied', '#/chat/../../x', '#/nowhere', '#/chat/%E0%A4%A']) expect(hashToPlace(h)).toBeNull();
  });
});
