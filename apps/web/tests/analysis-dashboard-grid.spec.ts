import { test, expect } from '@playwright/test';
import {
  initial,
  compact,
  change,
  collides,
  dashboardColumns,
  defaultTile,
  kinds,
  movePastOverlappingTiles,
  parseLayout,
  reorder,
  tileReadingOrder,
  type Tile,
} from '../src/analysisDashboardLayout';

test('tiles overlap only when distinct identities occupy the same cells', () => {
  const first: Tile = { id: 'outputs', x: 4, y: 2, w: 4, h: 2 };
  const second: Tile = { ...first, id: 'cost' };
  expect(collides(first, second)).toBe(true);
  expect(collides(first, { ...first, x: 5 })).toBe(false);
  for (const touching of [
    { ...second, x: 0 },
    { ...second, x: 8 },
    { ...second, y: 0 },
    { ...second, y: 4 },
  ]) {
    expect(collides(first, touching)).toBe(false);
    expect(collides(touching, first)).toBe(false);
  }
});

test('an overlapping tile moves just below the obstacle', () => {
  const obstacle: Tile = { id: 'cost', x: 0, y: 5, w: 4, h: 2 };
  const moving: Tile = { ...obstacle, id: 'outputs' };
  movePastOverlappingTiles(moving, [obstacle]);
  expect(moving).toEqual({ ...obstacle, id: 'outputs', y: 7 });
});

test('compaction stays below intervening tiles and moves into reachable empty rows', () => {
  const floor: Tile = { id: 'cost', x: 0, y: 0, w: 12, h: 2 };
  const column: Tile = { id: 'outputs', x: 0, y: 2, w: 4, h: 5 };
  const bridge: Tile = { id: 'latest', x: 0, y: 7, w: 8, h: 2 };
  const moving: Tile = { id: 'repeated', x: 4, y: 10, w: 4, h: 2 };
  expect(compact([floor, column, bridge, moving], floor.id)).toEqual([
    floor,
    column,
    bridge,
    { ...moving, y: 9 },
  ]);
  const obstacle = { ...floor, y: 3 };
  for (const y of [1, 2]) {
    expect(compact([obstacle, { ...moving, y }], obstacle.id)).toEqual([
      obstacle,
      { ...moving, y: 0 },
    ]);
  }
});

test('saved tiles keep their defaults and accept the last legal grid row', () => {
  expect(defaultTile('families')).toEqual({ id: 'families', x: 0, y: 0, w: 6, h: 5 });
  expect(defaultTile('latest')).toEqual({ id: 'latest', x: 0, y: 0, w: 4, h: 2 });
  const tile = defaultTile('outputs');
  expect(change([tile], tile.id, { y: -5 })).toEqual([{ ...tile, y: 0 }]);
  const edge = { ...tile, x: dashboardColumns - tile.w, y: kinds.length * 10 };
  expect(parseLayout(JSON.stringify({ version: 1, widgets: [edge] }))).toEqual([edge]);
  expect(() => parseLayout('null')).toThrow('Distribución inválida');
  expect(() => parseLayout('{"version":1,"widgets":[null]}')).toThrow('Distribución inválida');
});

test('reordering follows rows and columns, clamps ends and keeps every tile', () => {
  const first: Tile = { id: 'outputs', x: 0, y: 2, w: 4, h: 2 };
  const second: Tile = { id: 'cost', x: 4, y: 2, w: 4, h: 3 };
  const third: Tile = { id: 'repeated', x: 1, y: 5, w: 4, h: 2 };
  expect(tileReadingOrder(first, second)).toBe(-4);
  expect(tileReadingOrder(second, third)).toBe(-3);
  const items = [third, second, first];
  const arranged = (ordering: Tile[]) => {
    let y = 0;
    return ordering.map((tile) => {
      const result = { ...tile, x: 0, y };
      y += tile.h;
      return result;
    });
  };
  expect(reorder(items, second.id, -1)).toEqual(arranged([second, first, third]));
  expect(reorder(items, second.id, 1)).toEqual(arranged([first, third, second]));
  expect(reorder(items, first.id, -1)).toEqual(arranged([first, second, third]));
  expect(reorder(items, third.id, 1)).toEqual(arranged([first, second, third]));
});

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
  const { catalog, parseCardFilters } = await import('../src/analysisCardCatalog');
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
