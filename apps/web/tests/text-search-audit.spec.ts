import { expect, test } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { textSearch } from '../src/textSearch';

const sharedExamples: { query: string; value: string | null; matches: boolean }[] = JSON.parse(
  readFileSync(new URL('../../../tests/fixtures/text-search.json', import.meta.url), 'utf8'),
);

test('node applies the published Python and SQL wildcard cases', () => {
  for (const { query, value, matches } of sharedExamples)
    expect(textSearch(query)(value), JSON.stringify({ query, value })).toBe(matches);
});

test('wildcards preserve anchor boundaries, escaping and repeated fragments', () => {
  const cases = [
    ['AA*AA', 'AAA', false],
    ['AA*AA', 'AAAA', true],
    ['A*BB*BB', 'ABB', false],
    ['A**BB***BB', 'ABBBB', true],
    ['A*BB*Z', 'ABBQ', false],
    ['A*BB*Z', 'XABBZ', false],
    ['A*BB*Z', 'AXZ', false],
    ['~*', 'PIEZA * NUEVA', true],
    ['~*', 'PIEZA NUEVA', false],
    ['~~', 'PIEZA~NUEVA', true],
    ['A~Z', 'A~Z', true],
    ['A~Z', 'AZ', false],
    ['A~', 'A~', true],
  ] as const;
  for (const [query, value, matches] of cases)
    expect(textSearch(query)(value), JSON.stringify({ query, value })).toBe(matches);
});

test('word and accent options preserve literal and multi-field behavior', () => {
  const loose = textSearch(' registro proximo ', { words: true, ignoreAccents: true });
  expect(loose('Próximo registro')).toBe(true);
  expect(loose('Registro remoto')).toBe(false);
  expect(loose.fields(['Registro', 'Próximo'], true)).toBe(true);
  expect(loose.fields(['Registro', 'Próximo'])).toBe(false);
  expect(textSearch('proximo*')('Próximo')).toBe(false);
  expect(textSearch(' REGISTRO PRÓXIMO ').fields(['Registro', 'Próximo'], true)).toBe(true);
  expect(
    textSearch('registro*proximo', { ignoreAccents: true }).fields(['Registro', 'Próximo'], true),
  ).toBe(false);
  expect(textSearch('motor')(undefined)).toBe(false);
  expect(textSearch('').fields([], true)).toBe(true);
  expect(textSearch('*').fields([], true)).toBe(false);
});
