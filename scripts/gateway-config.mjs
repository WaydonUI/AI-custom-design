import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';

export const DEFAULT_IMAGE_MODEL = 'gpt-image-2.5-sunburst';

function pair(values, baseName, keyName, source) {
  const base = values[baseName]?.trim(), key = values[keyName]?.trim();
  if (!base || !key) return null;
  const url = new URL(base);
  if (!['https:', 'http:'].includes(url.protocol) || url.username || url.password || url.search || url.hash) {
    throw new Error('网关地址配置无效；请核对本地配置');
  }
  return {base: url.href.replace(/\/+$/, '').replace(/\/v1$/, ''), key,
    model: values.COMPANY_AI_MODEL || DEFAULT_IMAGE_MODEL, credentialSource: source};
}

export async function loadGatewayConfig({env = process.env, home = os.homedir(), readFile = fs.readFile} = {}) {
  // Never combine a base from one source with a key from another source.
  const supplied = pair(env, 'COMPANY_AI_BASE', 'COMPANY_AI_TOKEN', 'environment:company')
    || pair(env, 'ANTHROPIC_BASE_URL', 'ANTHROPIC_AUTH_TOKEN', 'environment:anthropic');
  if (supplied) return supplied;
  try {
    const raw = await readFile(path.join(home, '.claude', 'settings.json'), 'utf8');
    const configured = pair(JSON.parse(raw.replace(/^\uFEFF/, '')).env || {},
      'ANTHROPIC_BASE_URL', 'ANTHROPIC_AUTH_TOKEN', 'claude-settings');
    if (configured) return configured;
  } catch (error) {
    if (error.code !== 'ENOENT') throw new Error('无法读取本地网关配置；请检查settings.json，未提交请求');
  }
  try {
    const legacy = JSON.parse(await readFile(path.join(home, '.ai-platform', 'shared-gateway.json'), 'utf8'));
    const key = legacy.key || (await readFile(path.join(home, '.ai-platform', 'shared-gateway.key'), 'utf8')).trim();
    const configured = pair({ANTHROPIC_BASE_URL: legacy.base, ANTHROPIC_AUTH_TOKEN: key, COMPANY_AI_MODEL: legacy.model},
      'ANTHROPIC_BASE_URL', 'ANTHROPIC_AUTH_TOKEN', 'legacy-paired-gateway');
    if (configured) return configured;
  } catch (error) {
    if (error.code !== 'ENOENT') throw new Error('无法读取旧网关配置；未提交请求');
  }
  throw new Error('没有可用的成对网关地址与凭证；未提交请求');
}

export async function gatewayModels(config, fetcher = fetch, signal) {
  let response;
  try {
    const options = {headers: {Authorization: 'Bearer ' + config.key}, redirect: 'error',
      signal: signal ? AbortSignal.any([signal, AbortSignal.timeout(15000)]) : AbortSignal.timeout(15000)};
    response = await fetcher(config.base + '/model/info', options);
    if ([404, 405].includes(response.status)) response = await fetcher(config.base + '/v1/models', options);
  } catch {
    throw new Error('无法查询用户网关模型列表；未提交生图请求');
  }
  if (!response.ok) throw new Error('用户网关模型列表查询失败（HTTP ' + response.status + '）；未提交生图请求');
  const data = (await response.json()).data;
  if (!Array.isArray(data) || !data.length) throw new Error('用户网关未返回有效模型列表；未提交生图请求');
  const models = [...new Set(data.map(row => row.model_name || row.id).filter(name => typeof name === 'string'))];
  const imageModels = [...new Set(data.filter(row => row.model_info?.mode === 'image_generation'
    || !row.model_info?.mode && /image|dall|flux|seedream/i.test(row.model_name || row.id || ''))
    .map(row => row.model_name || row.id))];
  return {models, imageModels};
}
