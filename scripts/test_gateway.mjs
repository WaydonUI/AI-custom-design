import test from 'node:test';
import assert from 'node:assert/strict';
import {loadGatewayConfig, gatewayModels} from './gateway-config.mjs';
import {companyImage} from './company-image.mjs';

const config = {base: 'https://user-gateway.example', key: 'test-key', model: 'gpt-image-2'};
const jsonResponse = value => new Response(JSON.stringify(value), {headers: {'Content-Type': 'application/json'}});
const modelResponse = () => jsonResponse({data: [{model_name: 'gpt-image-2', model_info: {mode: 'image_generation'}}]});
function imageResponse() {
  const image = Buffer.alloc(40);
  Buffer.from([137,80,78,71,13,10,26,10]).copy(image);
  image.writeUInt32BE(64,16); image.writeUInt32BE(64,20);
  return jsonResponse({data: [{b64_json: image.toString('base64')}], id: 'test-generation'});
}

test('uses a complete user configuration instead of mixing a partial environment', async () => {
  const loaded = await loadGatewayConfig({env: {ANTHROPIC_BASE_URL: 'https://wrong.example'}, home: '/test',
    readFile: async () => JSON.stringify({env: {ANTHROPIC_BASE_URL: 'https://actual.example/v1', ANTHROPIC_AUTH_TOKEN: 'actual-key'}})});
  assert.equal(loaded.base, 'https://actual.example');
  assert.equal(loaded.key, 'actual-key');
  assert.equal(loaded.credentialSource, 'claude-settings');
});

test('explicit paired environment takes priority', async () => {
  const loaded = await loadGatewayConfig({env: {COMPANY_AI_BASE: 'https://selected.example', COMPANY_AI_TOKEN: 'selected-key'},
    readFile: async () => { throw Error('must not read another source'); }});
  assert.equal(loaded.base, 'https://selected.example');
});

test('no image model prevents any generation request', async () => {
  const calls = [];
  const fetcher = async (url, options) => { calls.push([url, options.method]); return jsonResponse({data: [{model_name: 'chat-model', model_info: {mode: 'chat'}}]}); };
  await assert.rejects(companyImage({width:64,height:64,prompt:'icon'},0,config,fetcher), /未提交生图/);
  assert.equal(calls.length, 1);
  assert.equal(calls[0][1], undefined);
});

test('model-list authentication failure cannot submit a generation', async () => {
  let calls = 0;
  await assert.rejects(companyImage({width:64,height:64,prompt:'icon'},0,config,async () => {
    calls++; return new Response('', {status:401});
  }), /模型列表查询失败/);
  assert.equal(calls, 1);
});

test('checks the selected model in the user gateway before posting exactly once', async () => {
  const calls = [];
  const result = await companyImage({width:64,height:64,prompt:'icon'},0,config,async (url, options) => {
    calls.push([url,options]); return calls.length === 1 ? modelResponse() : imageResponse();
  });
  assert.equal(calls.length,2);
  assert.equal(calls[0][0],config.base+'/model/info');
  assert.equal(calls[1][1].method,'POST');
  assert.equal(result.modelCheck.source,'user-gateway');
  assert.equal(result.modelCheck.model,'gpt-image-2');
});

test('PNG style references retain PNG MIME and filename in multipart requests', async () => {
  let sent;
  const data = 'data:image/png;base64,'+Buffer.from('fixture-image').toString('base64');
  await companyImage({width:64,height:64,prompt:'icon',reference:data,styleReference:data},0,config,async (url,options) => {
    if (url.endsWith('/model/info')) return modelResponse();
    sent=options.body; return imageResponse();
  });
  const images=sent.getAll('image[]');
  assert.equal(images.length,2);
  assert.equal(images[1].type,'image/png');
  assert.equal(images[1].name,'artwork.png');
});

test('falls back to the user gateway models endpoint only when metadata is unsupported', async () => {
  const calls=[];
  const result=await gatewayModels(config,async url=>{
    calls.push(url); return calls.length===1 ? new Response('',{status:404}) : jsonResponse({data:[{id:'gpt-image-2'}]});
  });
  assert.deepEqual(calls,[config.base+'/model/info',config.base+'/v1/models']);
  assert.deepEqual(result.imageModels,['gpt-image-2']);
});

test('interrupted generation is not retried', async () => {
  let calls=0;
  await assert.rejects(companyImage({width:64,height:64,prompt:'icon'},0,config,async()=>{
    calls++; if(calls===1)return modelResponse(); throw Error('network interrupted');
  }), /勿立即重复生成/);
  assert.equal(calls,2);
});

test('a standalone legacy key cannot infer a developer gateway address', async () => {
  const missing = () => Object.assign(new Error('missing'), {code:'ENOENT'});
  await assert.rejects(loadGatewayConfig({env:{},home:'/test',readFile:async name=>{
    if(name.endsWith('shared-gateway.key'))return 'legacy-test-key';
    throw missing();
  }}), /没有可用的成对网关地址/);
});

test('explicit transparent output is sent as image API parameters', async () => {
  let posted;
  const fetcher = async (url, options) => {
    if (url.endsWith('/model/info')) return modelResponse();
    posted = JSON.parse(options.body); return imageResponse();
  };
  await companyImage({prompt:'白色主体', width:64, height:64, background:'transparent', outputFormat:'png'}, 0, config, fetcher);
  assert.equal(posted.background, 'transparent'); assert.equal(posted.output_format, 'png');
});
