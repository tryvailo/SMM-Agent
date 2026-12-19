import test from 'node:test';
import assert from 'node:assert/strict';
import { BufferConnection } from './buffer.mjs';

test('SDK discovers Buffer, uses PKCE and verifies state before exchanging code', async (t) => {
  const base = 'https://auth.buffer.com';
  const origin = 'http://127.0.0.1:47841';
  const client = new BufferConnection(origin);
  const metadata = {
    issuer: base,
    authorization_endpoint: base + '/auth',
    token_endpoint: base + '/token',
    registration_endpoint: base + '/reg',
    token_endpoint_auth_methods_supported: ['none'],
    response_types_supported: ['code'],
    code_challenge_methods_supported: ['S256'],
  };
  let exchanged = false;
  t.mock.method(globalThis, 'fetch', async (input, opts) => {
    const u = new URL(input);
    if (u.pathname.includes('oauth-protected-resource'))
      return Response.json({ resource: 'https://mcp.buffer.com/mcp', authorization_servers: [base] });
    if (u.pathname.includes('oauth-authorization-server')) return Response.json(metadata);
    if (u.pathname === '/reg') return Response.json({ ...JSON.parse(opts.body), client_id: 'sample' });
    if (u.pathname === '/token') {
      const body = new URLSearchParams(opts.body);
      assert.ok(body.get('code_verifier'));
      assert.equal(body.get('redirect_uri'), origin + '/oauth/callback');
      exchanged = true;
      return Response.json({ token_type: 'Bearer', access_token: 'sample' });
    }
    throw Error('unexpected request');
  });
  client.connect = async () => {};
  client.call = async (name) =>
    name === 'get_account' ? { organizations: [{ id: 'o' }] } : { channels: [] };
  const url = new URL(await client.login());
  assert.equal(url.origin, base);
  assert.equal(url.searchParams.get('code_challenge_method'), 'S256');
  assert.match(url.searchParams.get('scope'), /assets:write/);
  await assert.rejects(client.callback('incorrect', 'sample'));
  assert.equal(exchanged, false);
  await client.callback(url.searchParams.get('state'), 'sample');
  assert.equal(exchanged, true);
  assert.equal(client.org, 'o');
  assert.equal(client.connected, true);
  assert.ok(!JSON.stringify(client.view()).includes('sample'));
  client.reset();
  assert.equal(client.connected, false);
});
