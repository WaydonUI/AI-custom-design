import test from 'node:test';
import assert from 'node:assert/strict';
import {analyzeIconStyle, reviewIcon, styleFields} from './icon-style-analysis.mjs';

const image = 'data:image/png;base64,fixture';
const completion = value => ({choices: [{finish_reason: 'stop', message: {content: JSON.stringify(value)}}]});

test('reference analysis declares all seven fields and structured area proportions', async () => {
  let request;
  await analyzeIconStyle({image, legacy: {material: '球形主体，数字7'}}, async payload => {
    request = payload; return completion({transferability: {checks: styleFields.map(field => ({field, passes: true, reason: '可迁移'}))}});
  }, 'available-vision-model');
  const schema = request.response_format.json_schema.schema;
  assert.deepEqual(schema.properties.style.required, styleFields);
  assert.deepEqual(schema.properties.style.properties.color.required, ['description', 'proportions', 'basis', 'tolerance']);
  assert.match(request.messages[0].content, /简体中文/);
  assert.match(request.messages[0].content, /银色表面白色高光归入银色/);
});

test('image QA exposes measured proportions and permits only subject/negative repairs', async () => {
  let request;
  await reviewIcon({image, subject: '长方体宝箱', style: {color: {}}, negative_auto: ['不移植数字']}, async payload => {
    request = payload; return completion({checks: {}, retry: {subject: '长方体宝箱', negative_auto: []}});
  }, 'available-vision-model');
  const schema = request.response_format.json_schema.schema;
  assert.deepEqual(schema.properties.retry.required, ['subject', 'negative_auto']);
  assert.ok(schema.properties.checks.properties.color.properties.measuredProportions);
  assert.match(request.messages[0].content, /不照抄目标值/);
});

test('truncated reference analysis cannot create a preset', async () => {
  await assert.rejects(analyzeIconStyle({image}, async () => ({choices: [{finish_reason: 'length', message: {content: '{}'}}]}), 'model'), /不完整/);
});
