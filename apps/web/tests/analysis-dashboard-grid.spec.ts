import { test, expect } from '@playwright/test';
import {
  initial,
  compact,
  change,
  collides,
  parseLayout,
  reorder,
} from '../src/analysisDashboardLayout';
test('grid constraints, collisions and persistence', () => {
  const result = change(initial, 'outputs', { x: 6, y: 2, w: 50, h: -5 });
  expect(result.find((t) => t.id === 'outputs')?.w).toBe(12);
  expect(result.some((t) => result.some((p) => collides(t, p)))).toBe(false);
  expect(parseLayout(JSON.stringify({ version: 1, widgets: result }))).toEqual(result);
  expect(parseLayout('{"version":1,"widgets":[]}')).toEqual([]);
  expect(() => parseLayout('{')).toThrow();
  expect(() =>
    parseLayout(JSON.stringify({ version: 1, widgets: [initial[0], initial[0]] })),
  ).toThrow();
  expect(reorder(initial, 'vehicles', -1)).toHaveLength(6);
  expect(compact(initial)).toEqual(initial);
});

test('repeated moves and resizes preserve identities, minima and non-overlap', () => {
  let layout = structuredClone(initial);
  for (let step = 0; step < 120; step++) {
    const id = initial[step % 6].id;
    layout = change(layout, id, { x: (step % 15) - 2, y: step % 9, w: step % 14, h: step % 12 });
    expect(layout.map((t) => t.id).sort()).toEqual(initial.map((t) => t.id).sort());
    expect(layout.some((t) => layout.some((p) => collides(t, p)))).toBe(false);
    expect(parseLayout(JSON.stringify({ version: 1, widgets: layout }))).toEqual(layout);
  }
  for (const widgets of [
    [{ ...initial[0], x: 11 }],
    [{ ...initial[0], h: 1 }],
    [{ ...initial[0], data: 'private' }],
    [null],
  ])
    expect(() => parseLayout(JSON.stringify({ version: 1, widgets }))).toThrow();
  expect(() => parseLayout('{"version":2,"widgets":[]}')).toThrow();
});

test('expanded catalog preserves v1 layouts and validates local scopes', async () => {
  const { kinds, catalog, parseCardFilters } = await import('../src/analysisCardCatalog');
  const { defaultTile } = await import('../src/analysisDashboardLayout');
  expect(kinds).toHaveLength(390);
  const expanded = compact(kinds.map((id, i) => ({ ...defaultTile(id), x: 0, y: i * 4 })));
  expect(parseLayout(JSON.stringify({ version: 1, widgets: expanded }))).toHaveLength(kinds.length);
  expect(catalog.demand.source).toBe('projection');
  expect(
    parseCardFilters(
      JSON.stringify({
        outputs: { componentScope: JSON.stringify(['FILTRO', '']) },
        demand: { horizon: 30 },
      }),
    ).demand?.horizon,
  ).toBe(30);
  for (const value of [
    { preventive: { condition: 'NUEVO' } },
    { outputs: { horizon: 30 } },
    { parts: { componentScope: '["X"]' } },
    { cost: { system: 9 } },
    { outputs: { unknown: true } },
  ]) {
    expect(() => parseCardFilters(JSON.stringify(value))).toThrow();
  }
});
