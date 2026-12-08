import {generatedImageSize} from './generated-image-size.mjs';
import {gatewayModels} from './gateway-config.mjs';
export async function companyImage(request, index, config, fetcher = fetch, signal) {
  if (!config) throw Error("Missing gateway configuration");
  signal?.throwIfAborted();
  const canvas=request.renderSize||request;
  const body = { model: request.imageModel || (request.engine === 'alternate' ? config.alternate : config.model), prompt: request.prompt + (request.items ? '\nTHIS IMAGE: '+request.items[index] : request.count > 1 ? `\nProduce variant/item ${index + 1} of ${request.count}, one image only.` : ''), n: 1, size: `${canvas.width}x${canvas.height}` };
  if (request.background) {
    if (!['transparent', 'opaque', 'auto'].includes(request.background)) throw new Error('背景参数无效');
    body.background = request.background;
  }
  if (request.outputFormat) {
    if (!['png', 'jpeg', 'webp'].includes(request.outputFormat)) throw new Error('图片输出格式参数无效');
    body.output_format = request.outputFormat;
  }
  const discovered = await gatewayModels(config, fetcher, signal).catch(error => { error.submissionState = 'not-submitted'; throw error; });
  if (!discovered.imageModels.includes(body.model)) { const error = new Error('用户网关未开放图片模型 ' + body.model + '；未提交生图请求'); error.submissionState = 'not-submitted'; throw error; }
  const modelCheck = {model: body.model, checkedAt: new Date().toISOString(), source: 'user-gateway'};
  const deadline=ms=>signal ? AbortSignal.any([signal,AbortSignal.timeout(ms)]) : AbortSignal.timeout(ms);
  let response;
  try {
    let url = config.base + '/v1/images/generations', payload = JSON.stringify(body), headers = { Authorization: `Bearer ${config.key}`, 'Content-Type':'application/json' };
    if (request.reference) {
      const [type, b64] = request.reference.split(';base64,');
      const form = new FormData();
      for (const [k,v] of Object.entries(body)) form.append(k, String(v));
      const field = request.styleReference ? 'image[]' : 'image';
      form.append(field, new Blob([Buffer.from(b64,'base64')], { type: type.slice(5) }), (request.styleReference ? 'wireframe.' : 'reference.') + type.split('/')[1]);
      if (request.styleReference) {
        const [artType, artBase64] = request.styleReference.split(';base64,');
        const mime = artType.slice(5);
        if (!['image/png', 'image/jpeg', 'image/webp'].includes(mime) || !artBase64) throw new Error('参考图格式无效');
        const artwork = Buffer.from(artBase64, 'base64');
        form.append(field, new Blob([artwork], {type: mime}), 'artwork.' + (mime === 'image/jpeg' ? 'jpg' : mime.split('/')[1]));
      }
      url = config.base + '/v1/images/edits'; payload = form; headers = { Authorization: `Bearer ${config.key}` };
    }
    response = await fetcher(url, { method:'POST', headers, redirect:'error', body:payload, signal:deadline(600000) });
  } catch { throw new Error('网关连接中断或等待超时；上游可能仍在处理，请先检查任务，勿立即重复生成'); }
  if(response.status===400){
    const detail=(await response.json().catch(()=>null))?.error;
    // Only expose known parameter names, never the provider message or submitted data.
    const param=['size','model','image','prompt','n','quality','output_format'].includes(detail?.param)?detail.param:null;
    const error=new Error('网关拒绝了这次请求（HTTP 400'+(param?'，字段 '+param:'，未提供可识别的字段')+'）');
    error.gatewayStatus=400;throw error;
  }
  if (!response.ok) throw new Error(({401:'公司网关认证失败',403:'当前账户没有模型权限',429:'网关额度不足或请求过于频繁',400:'网关拒绝图片参数',404:'网关未提供此图片接口'}[response.status] || `公司网关返回错误（${response.status}）`) + '；未自动重试');
  const json = await response.json(), item = json.data?.[0];
  let bytes;
  if (item?.b64_json) bytes = Buffer.from(item.b64_json, 'base64');
  else if (item?.url) {
    const url = new URL(item.url);
    if (!['http:','https:'].includes(url.protocol) || /^(localhost|127\.|0\.|\[?::1)/i.test(url.hostname)) throw new Error('网关返回的图片地址无效');
    const r = await fetcher(url.href, { signal:deadline(60000) });
    if (!r.ok) throw new Error('图片下载失败；生成可能已收费，请先核对任务');
    bytes = Buffer.from(await r.arrayBuffer());
  }
  const ext = bytes?.subarray(0,8).equals(Buffer.from([137,80,78,71,13,10,26,10])) ? 'png' : bytes?.[0] === 255 && bytes?.[1] === 216 ? 'jpg' : bytes?.toString('ascii',0,4) === 'RIFF' && bytes?.toString('ascii',8,12) === 'WEBP' ? 'webp' : null;
  if (!ext || bytes.length < 32 || bytes.length > 50 * 1024 * 1024) throw new Error('网关未返回有效图片；请核对上游结果，未自动重试');
  const dimensions=generatedImageSize(bytes,ext);
  const sizeError=request.requiresExactSize && (!dimensions || dimensions.width!==request.width || dimensions.height!==request.height) ? `网关返回${dimensions ? dimensions.width+'×'+dimensions.height : '未知尺寸'}图片，要求${request.width}×${request.height}；原图已保留供核对，未自动裁切或重试。` : undefined;
  const rawCost=response.headers.get('x-litellm-response-cost')?.trim();
  const amount=rawCost ? Number(rawCost) : NaN;
  const gatewayCostUsd=Number.isFinite(amount) && amount>=0 ? amount : null;
  return {bytes,ext,dimensions,sizeError,gatewayCostUsd,modelCheck,upstreamId:response.headers.get('x-litellm-call-id') || json.id || response.headers.get('x-request-id') || null};
}
