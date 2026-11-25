/** Geometry adapted from Parrilla · Moxen. See Moxen-LICENSE.txt. */
import { catalog, kinds, type Kind } from './analysisCardCatalog';
export { kinds, titles, type Kind } from './analysisCardCatalog';
export type Tile = { id: Kind; x: number; y: number; w: number; h: number };
export const dashboardColumns = 12;
const maxTileHeight = 10;
const lastTileRow = kinds.length * maxTileHeight;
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
export function defaultTile(id: Kind): Tile {
  const existing = initial.find((tile) => tile.id === id);
  if (existing) return existing;
  const [width, height] = minimum(id);
  return { id, x: 0, y: 0, w: width === 4 ? 6 : 4, h: height === 3 ? 5 : 2 };
}
export const collides = (a: Tile, b: Tile) =>
  a.id !== b.id && a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y;

export const tileReadingOrder = (a: Tile, b: Tile) => a.y - b.y || a.x - b.x;

export function movePastOverlappingTiles(tile: Tile, placed: readonly Tile[]) {
  let hit;
  while ((hit = placed.find((entry) => collides(tile, entry)))) tile.y = hit.y + hit.h;
}

export function compact(items: Tile[], fixed?: Kind): Tile[] {
  const placed: Tile[] = [];
  const chosen = items.find((t) => t.id === fixed);
  if (chosen) placed.push({ ...chosen });
  for (const old of [...items].sort(tileReadingOrder)) {
    if (old.id === fixed) continue;
    const tile = { ...old };
    while (tile.y > 0 && !placed.some((p) => collides({ ...tile, y: tile.y - 1 }, p))) tile.y--;
    movePastOverlappingTiles(tile, placed);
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
      next.w = Math.max(w, Math.min(dashboardColumns, next.w));
      next.h = Math.max(h, Math.min(maxTileHeight, next.h));
      next.x = Math.max(0, Math.min(dashboardColumns - next.w, next.x));
      next.y = Math.max(0, Math.min(lastTileRow, next.y));
      return next;
    }),
    id,
  );
}
const tileFields = new Set(['id', 'x', 'y', 'w', 'h']);

function isObject(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function isSavedTile(tile: unknown): tile is Tile {
  return (
    isObject(tile) &&
    Object.keys(tile).every((key) => tileFields.has(key)) &&
    kinds.includes(tile.id as Kind) &&
    [tile.x, tile.y, tile.w, tile.h].every(Number.isInteger)
  );
}

function fitsGrid({ id, x, y, w, h }: Tile) {
  const [minWidth, minHeight] = minimum(id);
  return (
    x >= 0 &&
    y >= 0 &&
    y <= lastTileRow &&
    w >= minWidth &&
    h >= minHeight &&
    h <= maxTileHeight &&
    x + w <= dashboardColumns
  );
}

function validGeometry(tiles: Tile[]) {
  return (
    tiles.every(fitsGrid) &&
    new Set(tiles.map((tile) => tile.id)).size === tiles.length &&
    !tiles.some((tile) => tiles.some((other) => collides(tile, other)))
  );
}

export function parseLayout(raw: string | null): Tile[] {
  if (raw === null) return structuredClone(initial);
  const value: unknown = JSON.parse(raw);
  if (!isObject(value) || value.version !== 1 || !Array.isArray(value.widgets))
    throw Error('Distribución inválida');
  const tiles: unknown[] = value.widgets;
  if (tiles.length > kinds.length || !tiles.every(isSavedTile) || !validGeometry(tiles))
    throw Error('Distribución inválida');
  return tiles;
}
export function reorder(items: Tile[], id: Kind, delta: number) {
  const sorted = [...items].sort(tileReadingOrder);
  const i = sorted.findIndex((t) => t.id === id);
  const j = Math.max(0, Math.min(sorted.length - 1, i + delta));
  [sorted[i], sorted[j]] = [sorted[j], sorted[i]];
  return compact(sorted.map((t, n) => ({ ...t, x: 0, y: n * 10 })));
}
