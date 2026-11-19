import { expect, test } from './officeFixture';
import { readFileSync } from 'node:fs';

const cases: { query: string; value: string | null; matches: boolean }[] = JSON.parse(
  readFileSync(new URL('../../../tests/fixtures/text-search.json', import.meta.url), 'utf8'),
);

test('text search follows the shared Python and SQL contract', async ({ page }) => {
  await page.goto('/app');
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
