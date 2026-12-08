import fs from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {analyze} from './reference-analysis.mjs';
import {analyzeIconStyle, reviewIcon} from './icon-style-analysis.mjs';
import {companyImage} from './company-image.mjs';
import {loadGatewayConfig, gatewayModels} from './gateway-config.mjs';
import {demoRules} from './demo-request.mjs';
import {layoutPrompt} from './layout-prompt.mjs';

async function jsonCall(route, payload, config) {
  const headers = {Authorization: 'Bearer ' + config.key};
  const init = {headers, redirect: 'error', signal: AbortSignal.timeout(payload ? 180000 : 15000)};
  if (payload) Object.assign(init, {method: 'POST', body: JSON.stringify(payload)}), headers['Content-Type'] = 'application/json';
  const response = await fetch(config.base + route, init);
  if (!response.ok) throw Error('Gateway HTTP ' + response.status + ' ' + route);
  const cost = response.headers.get('x-litellm-response-cost');
  return {json: await response.json(), costUsd: cost?.trim() && Number.isFinite(Number(cost)) ? Number(cost) : null,
    callId: response.headers.get('x-litellm-call-id')};
}
async function run() {
  const action = process.argv[2];
  if (!['models', 'gateway-status', 'rules', 'analyze', 'analyze-icon-style', 'review-icon', 'image'].includes(action)) throw Error('Unknown action');
  if (action === 'models' || action === 'gateway-status') {
    const config = await loadGatewayConfig(), discovered = await gatewayModels(config);
    const models = discovered.imageModels;
    return action === 'models' ? models : {gatewayHost: new URL(config.base).host,
      credentialSource: config.credentialSource, imageModels: models,
      defaultModel: config.model, defaultModelAvailable: models.includes(config.model)};
  }
  const chunks = [];
  for await (const chunk of process.stdin) chunks.push(chunk);
  const input = JSON.parse(Buffer.concat(chunks).toString('utf8'));
  if (action === 'rules') {
    const catalog = JSON.parse(await fs.readFile(new URL('./demo-gateway-layout.json', import.meta.url), 'utf8'));
    const brief = input.workflowMode === 'reference-direct' ? input.prompt : layoutPrompt(input);
    const {prompt, renderSize} = demoRules(catalog)({...input, prompt: brief});
    return {prompt, renderSize};
  }
  const config = await loadGatewayConfig();
  if (action === 'analyze-icon-style' || action === 'review-icon') {
    const discovered = await gatewayModels(config);
    const model = input.analysisModel || 'gpt-5.4-mini';
    if (!discovered.models.includes(model)) throw Error('用户网关没有所选视觉分析模型；未提交生图');
    let receipt;
    const post = async payload => {
      const {json, ...meta} = await jsonCall('/v1/chat/completions', payload, config);
      receipt = meta; return json;
    };
    const result = action === 'analyze-icon-style' ? await analyzeIconStyle(input, post, model) : await reviewIcon(input, post, model);
    return {...result, analysisReceipt: {...receipt, model, credentialSource: config.credentialSource}};
  }
  if (action === 'analyze') {
    const discovered = await gatewayModels(config);
    if (!discovered.models.includes('gpt-5.4-mini')) throw Error('用户网关没有参考分析模型gpt-5.4-mini；未提交分析请求');
    let receipt;
    const result = await analyze(input, async payload => {
      const {json, ...meta} = await jsonCall('/v1/chat/completions', payload, config);
      receipt = meta;
      return json;
    });
    return {...result, ...receipt, credentialSource: config.credentialSource};
  }
  const {dest, ...request} = input;
  const result = await companyImage(request, 0, config);
  await fs.writeFile(dest, result.bytes, {flag: 'wx'});
  return {format: result.ext, dimensions: result.dimensions, costUsd: result.gatewayCostUsd,
    callId: result.upstreamId, imageSha256: createHash('sha256').update(result.bytes).digest('hex'), credentialSource: config.credentialSource,
    modelCheck: result.modelCheck};
}
run().then(value => console.log(JSON.stringify(value))).catch(error => {
  console.error(error.submissionState ? JSON.stringify({message: error.message, submissionState: error.submissionState}) : error.message); process.exitCode = 1;
});
