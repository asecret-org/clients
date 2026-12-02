// The SDK against the protocol's wire fixtures, and discovery against a stand-in server.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { connectServer, discover, privateSaveLink, ServerError } from '../src/agent.js';
import { conforms } from '../src/wire.js';

const fixtures = JSON.parse(readFileSync(new URL('fixtures.json', import.meta.url), 'utf8'));

test('every wire fixture is accepted or refused as the protocol says', () => {
  for (const { shape, valid, message } of fixtures) assert.equal(conforms(shape, message), valid, shape);
});

const origin = 'https://server.example';
const discovery = {
  versions: ['0.2'],
  profiles: ['agent-http', 'private-save-link'],
  operations: ['details.save'],
  api_base: origin + '/v1',
  save_detail_types: ['postal_address'],
  server_info_url: origin + '/about',
};
/** @param {Record<string, [number, unknown]>} routes */
const serve = (routes) => async (url) => {
  const [status, body] = routes[new URL(url).pathname] ?? [404, { error: 'not_found' }];
  return new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } });
};

test('discover reads a 0.2 server and refuses one that only speaks 0.1', async () => {
  const found = await discover(origin, { fetcher: serve({ '/.well-known/asecret': [200, discovery] }) });
  assert.equal(found.api_base, origin + '/v1');
  assert.equal(found.server_info_url, origin + '/about');
  await assert.rejects(
    discover(origin, { fetcher: serve({ '/.well-known/asecret': [200, { ...discovery, versions: ['0.1'] }] }) }),
    /0\.2/,
  );
  await assert.rejects(discover('https://server.example/path'), /origin/);
});

test('a save link comes only for a type the server offers', async () => {
  const fetcher = serve({ '/.well-known/asecret': [200, discovery] });
  assert.equal(await privateSaveLink(origin, 'postal_address', { fetcher }), origin + '/save/postal_address');
  await assert.rejects(privateSaveLink(origin, 'email', { fetcher }));
});

test('connectServer needs a token, and server errors carry their code', async () => {
  const fetcher = serve({ '/.well-known/asecret': [200, discovery], '/v1/requests/abc': [401, { error: 'invalid_token' }] });
  await assert.rejects(connectServer(origin, { fetcher }), /token/);
  const server = await connectServer(origin, { accessToken: 't', fetcher });
  await assert.rejects(server.status('abc'), (error) => error instanceof ServerError && error.code === 'invalid_token');
});
