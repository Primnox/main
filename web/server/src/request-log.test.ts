import Fastify from 'fastify';
import { expect, it } from 'vitest';
import { loggedUrl, requestLogged } from './request-log.js';

it('leaves whose page an admin looked at out of the log', () => {
  expect(loggedUrl('/admin/people/sam%2Bbeta%40example.com/credit')).toBe('/admin/people/…/credit');
  expect(loggedUrl('/admin/people/sam@example.com')).toBe('/admin/people/…');
  expect(loggedUrl('/x?who=sam%40example.com&n=2')).toBe('/x?who=…&n=2');
  expect(loggedUrl('/docs/enter?t=abc.def')).toBe('/docs/enter?t=…');
  expect(loggedUrl('/admin/log?before=20')).toBe('/admin/log?before=20'); // what helps to find a fault stays
});

it('in what the server really writes', async () => {
  const lines: string[] = [];
  const app = Fastify({ logger: { level: 'info', serializers: { req: requestLogged }, stream: { write: (l: string) => void lines.push(l) } } });
  app.get('/admin/people/:email', async () => ({}));
  await app.inject({ url: '/admin/people/sam%40example.com' });
  await app.close();
  expect(lines.join('')).toContain('"url":"/admin/people/…"');
  expect(lines.join('')).not.toContain('sam');
});
