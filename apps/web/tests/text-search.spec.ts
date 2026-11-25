import { expect, test } from './officeFixture';
import { readFileSync } from 'node:fs';
import { textSearch } from '../src/textSearch';

const cases: { query: string; value: string | null; matches: boolean }[] = JSON.parse(
  readFileSync(new URL('../../../tests/fixtures/text-search.json', import.meta.url), 'utf8'),
);

test('text search follows the shared Python and SQL contract', async ({ page }) => {
  await page.goto('/app', { waitUntil: 'domcontentloaded' });
  const results = await page.evaluate(async (values) => {
    const path = '/src/textSearch.ts';
    const { textSearch } = await import(path);
    return values.map((row) => textSearch(row.query)(row.value));
  }, cases);
  expect(results).toEqual(cases.map((row) => row.matches));
  const options = await page.evaluate(async () => {
    const path = '/src/textSearch.ts';
    const { textSearch } = await import(path);
    return [
      textSearch('registro sin', { words: true, ignoreAccents: true })('Sin registro'),
      textSearch('*registro*sin*', { words: true, ignoreAccents: true })('Sin registro'),
      textSearch('pro*', { words: true, ignoreAccents: true })('Próximo'),
      textSearch('0108*').fields(['ACEITE', '0108.N'], true),
      textSearch('ACEITE*MOTOR').fields(['ACEITE', 'MOTOR'], true),
    ];
  });
  expect(options).toEqual([true, false, true, true, false]);
});

test('neutral searches accept all candidates without normalizing their text', () => {
  const options = { words: true, ignoreAccents: true };
  const patterns = ['', '  ', '*', ' *** '];
  const candidates = ['ÁRBOL', 'MOTOR', null, ''];
  let normalizations = 0;
  const normalize = String.prototype.normalize;
  String.prototype.normalize = function (this: string, form) {
    if (candidates.includes(String(this))) normalizations++;
    return normalize.call(this, form);
  };
  try {
    for (const pattern of patterns) {
      const matches = textSearch(pattern, options);
      // Count candidate work after compiling the query.
      normalizations = 0;
      expect(candidates.filter(matches)).toEqual(candidates);
      expect(matches.fields(candidates)).toBe(true);
      expect(normalizations, pattern).toBe(0);
    }
  } finally {
    String.prototype.normalize = normalize;
  }
  expect(textSearch('').fields([], true)).toBe(true);
  expect(textSearch('*').fields([], true)).toBe(false);
  const exactPhrase = textSearch('ACEITE MOTOR');
  expect(exactPhrase.fields(['ACEITE', 'MOTOR'])).toBe(false);
  expect(exactPhrase.fields(['ACEITE', 'MOTOR'], true)).toBe(true);
});
