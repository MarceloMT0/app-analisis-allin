import assert from 'node:assert/strict';
import { test } from '@playwright/test';
import { parseScheduleDemandProduct } from '../src/scheduleDemandProduct';

test('demand product bookmarks preserve the exact code and unit', () => {
  const product = { unit: 'GLN', code: 'QA/Ñ+02.N' };
  assert.deepEqual(parseScheduleDemandProduct(JSON.stringify(product)), product);
  assert.deepEqual(parseScheduleDemandProduct('{"code":" MIXTO ", "unit":"un"}'), {
    code: ' MIXTO ',
    unit: 'un',
  });
});

test('demand product bookmarks require a nonempty string in each field', () => {
  for (const raw of [
    null,
    '',
    '{',
    'null',
    '123',
    '[]',
    '{}',
    '{"code":"C"}',
    '{"unit":"UN"}',
    '{"code":5,"unit":"UN"}',
    '{"code":"C","unit":5}',
    '{"code":"","unit":"UN"}',
    '{"code":"C","unit":" "}',
  ]) {
    assert.equal(parseScheduleDemandProduct(raw), null, String(raw));
  }
});

test('demand product fields honor the API limits in Unicode code points', () => {
  const product = { code: 'Ñ'.repeat(200), unit: '𐌰'.repeat(50) };
  assert.deepEqual(parseScheduleDemandProduct(JSON.stringify(product)), product);
  assert.equal(
    parseScheduleDemandProduct(JSON.stringify({ ...product, code: product.code + 'X' })),
    null,
  );
  assert.equal(
    parseScheduleDemandProduct(JSON.stringify({ ...product, unit: product.unit + 'X' })),
    null,
  );
});
