import Fastify from 'fastify';
import { describe, expect, it } from 'vitest';
import { answerFor, emptyBody } from './errors.js';

describe('an error nobody caught', () => {
  it('is the request’s fault when the database could not read a value in it', () => {
    expect(answerFor({ code: '22021', message: 'invalid byte sequence for encoding "UTF8": 0x00' })).toEqual({ status: 400, error: 'That request has something in it this server can’t read.' });
    expect(answerFor({ code: '22P02', message: 'invalid input syntax for type integer' }).status).toBe(400);
  });

  it('never tells anybody what went wrong inside', () => {
    expect(answerFor({ message: 'connect ECONNREFUSED 10.0.0.5:5432' })).toEqual({ status: 500, error: 'internal' });
    expect(answerFor({ code: '23505', message: 'duplicate key value violates "users_email"' })).toEqual({ status: 500, error: 'internal' });
    expect(answerFor({ statusCode: 413, message: 'Request body is too large' })).toEqual({ status: 413, error: 'Request body is too large' });
  });
});

it('says so when the database is away, and that it passes', () => {
  const away = { status: 503, error: 'Primnox’s server can’t reach its database just now. Try again in a minute.' };
  for (const err of [
    { code: '57P01', message: 'terminating connection due to administrator command' },
    { code: '53300', message: 'sorry, too many clients already' },
    { code: 'ECONNREFUSED', message: 'connect ECONNREFUSED 10.0.0.5:5432' },
    { message: 'timeout exceeded when trying to connect' },
    { message: 'Connection terminated unexpectedly' },
  ])
    expect(answerFor(err)).toEqual(away);
});

it('reads a request with no JSON as an empty one', async () => {
  const app = Fastify();
  app.addHook('preHandler', emptyBody);
  app.post('/x', async (req) => ({ got: (req.body as { a?: string }).a ?? 'nothing' }));
  expect((await app.inject({ method: 'POST', url: '/x' })).json()).toEqual({ got: 'nothing' });
  expect((await app.inject({ method: 'POST', url: '/x', headers: { 'content-type': 'application/json' }, payload: 'null' })).json()).toEqual({ got: 'nothing' });
  expect((await app.inject({ method: 'POST', url: '/x', payload: { a: 'b' } })).json()).toEqual({ got: 'b' });
});
