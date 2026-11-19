/** Geometry adapted from Parrilla · Moxen. See Moxen-LICENSE.txt. */
import { catalog, kinds, type Kind } from './analysisCardCatalog';
export { kinds, titles, type Kind } from './analysisCardCatalog';
export type Tile = { id: Kind; x: number; y: number; w: number; h: number };
export const initial: Tile[] = [
  { id: 'outputs', x: 0, y: 0, w: 4, h: 2 },
  { id: 'cost', x: 4, y: 0, w: 4, h: 2 },
  { id: 'repeated', x: 8, y: 0, w: 4, h: 2 },
  { id: 'evolution', x: 0, y: 2, w: 12, h: 4 },
  { id: 'components', x: 0, y: 6, w: 6, h: 5 },
  { id: 'vehicles', x: 6, y: 6, w: 6, h: 5 },
];
export const minimum = (id: Kind) =>
  catalog[id].visual === 'indicator'
    ? [3, 2]
    : catalog[id].source === 'extended'
      ? [4, 3]
      : id === 'evolution'
        ? [6, 4]
        : [
              'components',
              'vehicles',
              'families',
              'systems',
              'parts',
              'fleet',
              'preventive',
            ].includes(id)
          ? [4, 3]
          : [3, 2];
export const defaultTile = (id: Kind): Tile =>
  initial.find((t) => t.id === id) || {
    id,
    x: 0,
    y: 0,
    w: minimum(id)[0] === 4 ? 6 : 4,
    h: minimum(id)[1] === 3 ? 5 : 2,
  };
export const collides = (a: Tile, b: Tile) =>
  a.id !== b.id && a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y;
export function compact(items: Tile[], fixed?: Kind): Tile[] {
  const placed: Tile[] = [];
  const chosen = items.find((t) => t.id === fixed);
  if (chosen) placed.push({ ...chosen });
  for (const old of [...items].sort((a, b) => a.y - b.y || a.x - b.x)) {
    if (old.id === fixed) continue;
    const tile = { ...old };
    while (tile.y > 0 && !placed.some((p) => collides({ ...tile, y: tile.y - 1 }, p))) tile.y--;
    let hit;
    while ((hit = placed.find((p) => collides(tile, p)))) tile.y = hit.y + hit.h;
    placed.push(tile);
  }
  return items.map((t) => placed.find((p) => p.id === t.id)!);
}
export function change(items: Tile[], id: Kind, values: Partial<Tile>) {
  return compact(
    items.map((t) => {
      if (t.id !== id) return t;
      const next = { ...t, ...values };
      const [w, h] = minimum(id);
      next.w = Math.max(w, Math.min(12, next.w));
      next.h = Math.max(h, Math.min(10, next.h));
      next.x = Math.max(0, Math.min(12 - next.w, next.x));
      next.y = Math.max(0, Math.min(kinds.length * 10, next.y));
      return next;
    }),
    id,
  );
}
export function parseLayout(raw: string | null): Tile[] {
  if (raw === null) return structuredClone(initial);
  const value = JSON.parse(raw);
  if (value.version !== 1 || !Array.isArray(value.widgets) || value.widgets.length > kinds.length)
    throw Error('Distribución inválida');
  const tiles = value.widgets as Tile[];
  if (
    tiles.some(
      (t) =>
        !t ||
        typeof t !== 'object' ||
        Array.isArray(t) ||
        Object.keys(t).some((key) => !['id', 'x', 'y', 'w', 'h'].includes(key)) ||
        !kinds.includes(t.id) ||
        ![t.x, t.y, t.w, t.h].every(Number.isInteger) ||
        t.x < 0 ||
        t.y < 0 ||
        t.y > kinds.length * 10 ||
        t.w < minimum(t.id)[0] ||
        t.h < minimum(t.id)[1] ||
        t.w > 12 ||
        t.h > 10 ||
        t.x + t.w > 12,
    ) ||
    new Set(tiles.map((t) => t.id)).size !== tiles.length ||
    tiles.some((t) => tiles.some((p) => collides(t, p)))
  )
    throw Error('Distribución inválida');
  return tiles;
}
export function reorder(items: Tile[], id: Kind, delta: number) {
  const sorted = [...items].sort((a, b) => a.y - b.y || a.x - b.x);
  const i = sorted.findIndex((t) => t.id === id);
  const j = Math.max(0, Math.min(sorted.length - 1, i + delta));
  [sorted[i], sorted[j]] = [sorted[j], sorted[i]];
  return compact(sorted.map((t, n) => ({ ...t, x: 0, y: n * 10 })));
}
