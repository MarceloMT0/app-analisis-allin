import { expect, test } from '@playwright/test';
import { cardVisualType, catalog, groups, kinds } from '../src/analysisCardCatalog';
import {
  containerChoices,
  containerPreview,
  sharedContainerScope,
} from '../src/analysisContainerChoices';
import {
  chartFamilies,
  chartFamily,
  containerType,
  containerTypes,
  type ContainerType,
} from '../src/analysisContainers';
import { initial } from '../src/analysisDashboardLayout';
import { textSearch } from '../src/textSearch';

test('one-pass container groups preserve the card order, category order, wildcard and chart type', () => {
  for (const type of Object.keys(containerTypes) as ContainerType[]) {
    for (const family of ['', ...chartFamilies]) {
      for (const query of [
        '',
        'analis*',
        'líquidos',
        'liquidos',
        'costo',
        '___',
        'flota composición',
        'Costo salidas',
        ...chartFamilies,
      ]) {
        const matches = textSearch(query, { words: true, ignoreAccents: true });
        const expected = kinds.filter(
          (id) =>
            containerType(id) === type &&
            (!family || chartFamily(id) === family) &&
            matches(
              [
                catalog[id].title,
                catalog[id].group,
                cardVisualType(id),
                containerTypes[type].label,
                type === 'chart' ? chartFamily(id) : '',
              ].join(' '),
            ),
        );
        const categories = groups
          .map((group) => ({ group, cards: expected.filter((id) => catalog[id].group === group) }))
          .filter(({ cards }) => cards.length);
        expect(containerChoices(type, family, query)).toEqual({
          count: expected.length,
          categories,
        });
      }
    }
  }
});

test('container previews distinguish an addition, a locked type, and an existing selection', () => {
  const target = 'doc_06_identity';
  expect(containerPreview(initial, null, target, false)).toEqual({ error: '', growth: null });
  expect(containerPreview(initial, 'outputs', target, false).error).toContain('Cambiar tipo');
  expect(containerPreview(initial, 'outputs', target, true).growth?.id).toBe(target);
  expect(containerPreview(initial, 'outputs', 'cost', false).error).toMatch(/ya está visible/);
  expect(containerPreview(initial, 'outputs', null, false)).toEqual({ error: '', growth: null });
  expect(sharedContainerScope([])).toBeNull();
  expect(sharedContainerScope(['outputs'])).toBe('Período seleccionado');
});
