import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StreamableHTTPClientTransport } from '@modelcontextprotocol/sdk/client/streamableHttp.js';
import { auth } from '@modelcontextprotocol/sdk/client/auth.js';
import { randomBytes } from 'node:crypto';
import { setTimeout as sleep } from 'node:timers/promises';

const serverUrl = new URL('https://mcp.buffer.com/mcp');
const scope = 'account:read posts:read posts:write assets:read assets:write offline_access';
const nonce = () => randomBytes(24).toString('hex');
export class Problem extends Error {}
export function check(ok, msg) {
  if (!ok) throw new Problem(msg);
}
function checkedFetch(url, options = {}) {
  const u = new URL(url instanceof Request ? url.url : url);
  check(
    ['https://auth.buffer.com', 'https://mcp.buffer.com'].includes(u.origin),
    'Неизвестный адрес авторизации',
  );
  return fetch(url, {
    ...options,
    redirect: 'error',
    signal: options.signal || AbortSignal.timeout(20000),
  });
}
function list(data, key) {
  const r = data?.[key] ?? data;
  const rows = r?.nodes ?? r?.items ?? r?.edges ?? r;
  check(Array.isArray(rows), 'Buffer вернул неизвестный формат списка. Проверьте подключение.');
  return rows.map((x) => x.node ?? x);
}
function result(r) {
  check(!r.isError, 'Buffer отклонил запрос. Проверьте права, параметры публикации и лимиты.');
  let d = r.structuredContent;
  if (!d) {
    for (const block of r.content ?? []) {
      if (block.type !== 'text') continue;
      try {
        d = JSON.parse(block.text);
        break;
      } catch {}
    }
  }
  check(d, 'Не удалось прочитать ответ Buffer.');
  if (typeof d.result === 'string') {
    try {
      return JSON.parse(d.result);
    } catch {}
  }
  return d.data ?? d.result ?? d;
}

export class BufferConnection {
  constructor(origin) {
    this.origin = origin;
    this.reset();
  }
  reset() {
    this.client?.close().catch(() => {});
    this.client = null;
    this.pending = null;
    this.provider = null;
    this.organizations = [];
    this.channels = [];
    this.org = '';
    this.connected = false;
    this.generation = nonce();
  }
  async login() {
    this.reset();
    const state = nonce(),
      redirectUrl = this.origin + '/oauth/callback';
    let info, tokens, verifier, target;
    const provider = {
      redirectUrl,
      clientMetadata: {
        client_name: 'SMM Agent Calendar',
        redirect_uris: [redirectUrl],
        grant_types: ['authorization_code', 'refresh_token'],
        response_types: ['code'],
        token_endpoint_auth_method: 'none',
        scope,
      },
      state: () => state,
      clientInformation: () => info,
      saveClientInformation: (v) => {
        info = v;
      },
      tokens: () => tokens,
      saveTokens: (v) => {
        tokens = v;
      },
      saveCodeVerifier: (v) => {
        verifier = v;
      },
      codeVerifier: () => verifier,
      redirectToAuthorization: (u) => {
        check(u.origin === 'https://auth.buffer.com', 'Неизвестный адрес Buffer');
        target = u.href;
      },
      invalidateCredentials: (what) => {
        if (what === 'all' || what === 'tokens') tokens = undefined;
        if (what === 'all' || what === 'client') info = undefined;
      },
    };
    await auth(provider, { serverUrl, scope, fetchFn: checkedFetch });
    check(target, 'Buffer не вернул ссылку для входа.');
    this.pending = { provider, state, until: Date.now() + 600000 };
    return target;
  }
  async callback(state, authorizationCode) {
    const p = this.pending;
    check(
      p && p.state === state && Date.now() < p.until && authorizationCode,
      'Ссылка устарела. Повторите вход.',
    );
    this.pending = null;
    const response = await auth(p.provider, {
      serverUrl,
      scope,
      authorizationCode,
      fetchFn: checkedFetch,
    });
    check(response === 'AUTHORIZED', 'Не удалось завершить вход.');
    this.provider = p.provider;
    await this.connect();
    const account = await this.call('get_account', {});
    this.organizations = list(account.account ?? account, 'organizations').map((o) => ({
      id: o.id,
      name: o.name || o.id,
    }));
    if (this.organizations.length === 1) await this.select(this.organizations[0].id);
    this.connected = true;
  }
  async connect() {
    const transport = new StreamableHTTPClientTransport(serverUrl, {
      authProvider: this.provider,
      fetch: checkedFetch,
    });
    this.client = new Client({ name: 'smm-agent-calendar', version: '1.0.0' });
    await this.client.connect(transport);
  }
  async call(name, args) {
    check(this.client, 'Сначала подключите Buffer.');
    return result(await this.client.callTool({ name, arguments: args }));
  }
  async select(id) {
    check(
      this.organizations.some((x) => x.id === id),
      'Выберите организацию Buffer.',
    );
    const rows = list(await this.call('list_channels', { organizationId: id }), 'channels');
    const channels = rows
      .map((c) => ({
        id: c.id,
        name: c.name || c.displayName || c.id,
        platform: String(c.service).toLowerCase(),
        available: !(
          c.isDisconnected ||
          c.disconnected ||
          c.isConnected === false ||
          c.isLocked ||
          c.connectionStatus === 'disconnected'
        ),
        personal: /personal/i.test(c.type || ''),
      }))
      .filter((c) => c.id && ['tiktok', 'instagram'].includes(c.platform));
    this.org = id;
    this.channels = channels;
    return channels;
  }
  view() {
    return {
      connected: this.connected,
      organizations: this.organizations,
      org: this.org,
      channels: this.channels,
    };
  }
}

export function postArgs(slot, assetId) {
  const metadata =
    slot.platform === 'instagram'
      ? { instagram: { type: 'reel', shouldShareToFeed: slot.feed } }
      : { tiktok: { isAiGenerated: slot.ai, isBrandOrganic: slot.promo, isBrandedContent: false } };
  return {
    channelId: slot.channel,
    mode: 'customScheduled',
    dueAt: slot.dueAt,
    schedulingType: slot.mode,
    text: slot.text,
    assets: [{ id: assetId, type: 'video' }],
    metadata,
  };
}
export async function upload(conn, slot, bytes, put = fetch) {
  const r = await conn.call('upload_asset', {
    organizationId: slot.org,
    file: { name: 'video.mp4', size: bytes.length },
  });
  const a = r.asset ?? r;
  const url = new URL(r.uploadUrl ?? r.uploadURL ?? a.uploadUrl ?? r.upload?.url);
  check(
    url.origin === 'https://uploads.buffer.com' && !url.username && !url.password,
    'Неожиданный адрес загрузки Buffer.',
  );
  const response = await put(url, {
    method: 'PUT',
    body: bytes,
    headers: { 'Content-Type': 'video/mp4' },
    redirect: 'error',
    signal: AbortSignal.timeout(120000),
  });
  check(response.ok, 'Buffer не принял файл. Публикация не создана.');
  const body = await response.json().catch(() => ({}));
  let asset = body.asset ?? body.data?.asset ?? body.data ?? body;
  const id = a.id ?? r.assetId ?? asset.id;
  check(id && (!asset.id || id === asset.id), 'Buffer не подтвердил идентификатор видео.');
  for (let i = 0; i < 8; i++) {
    if (asset.status === 'ready') return id;
    check(asset.status !== 'failed', 'Не удалось обработать видео.');
    await sleep(2000 + i * 1000);
    const items = list(
      await conn.call('list_assets', { organizationId: slot.org, ids: [id] }),
      'assets',
    );
    asset = items.find((x) => x.id === id) ?? {};
  }
  check(asset.status === 'ready', 'Buffer ещё обрабатывает файл. Пост не создан.');
  return id;
}
export function unpackPost(data) {
  const post = data.post ?? data;
  check(post.id && typeof post.status === 'string', 'Нужно проверить статус задания в Buffer.');
  const statuses = ['scheduled', 'sending', 'sent', 'error', 'draft', 'needs_approval'];
  return {
    postId: post.id,
    status: statuses.includes(post.status) ? post.status : 'unknown',
    actualDueAt: post.dueAt ?? null,
    sentAt: post.sentAt ?? null,
    externalId: post.externalId ?? post.serviceId ?? null,
  };
}
export async function reconcile(conn, slot) {
  if (slot.postId) {
    const post = unpackPost(await conn.call('get_post', { postId: slot.postId }));
    check(post.postId === slot.postId, 'Buffer вернул другой ID поста.');
    return post;
  }
  const data = await conn.call('list_posts', {
    organizationId: slot.org,
    channelIds: [slot.channel],
    dueAt: {
      start: new Date(Date.parse(slot.dueAt) - 60000).toISOString(),
      end: new Date(Date.parse(slot.dueAt) + 60000).toISOString(),
    },
    first: 100,
  });
  const matches = list(data, 'posts').filter(
    (x) =>
      Date.parse(x.dueAt) === Date.parse(slot.dueAt) &&
      x.text === slot.text &&
      (x.channelId ?? x.channel?.id) === slot.channel &&
      x.assets?.some((a) => a.id === slot.assetId),
  );
  check(
    matches.length === 1,
    'Нет однозначного совпадения. Проверьте очередь в Buffer. Повторная отправка заблокирована.',
  );
  return unpackPost(matches[0]);
}
