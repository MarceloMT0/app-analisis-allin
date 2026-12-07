import {
  cardVisualType,
  catalog,
  groups,
  isHistorical,
  kinds,
  type Kind,
} from './analysisCardCatalog';
import {
  chartFamily,
  containerType,
  containerTypes,
  replaceContainer,
  type ContainerType,
} from './analysisContainers';
import { defaultTile, type Tile } from './analysisDashboardLayout';
import { textSearch } from './textSearch';
import descriptions from './analysisContainerDescriptions.json' with { type: 'json' };

export type ContainerCategory = { group: string; cards: Kind[] };

export const outputLeaderVariants = [
  { id: 'doc_01_leader_padron', label: 'Padrón' },
  { id: 'doc_01_leader_component', label: 'Componente' },
  { id: 'doc_01_leader_family', label: 'Familia' },
  { id: 'doc_01_leader_system', label: 'Sistema' },
  { id: 'doc_01_leader_code', label: 'Producto' },
  { id: 'doc_01_leader_month', label: 'Mes' },
] as const;

const outputLeaderTitle = 'Mayor número de salidas';

export function isOutputLeader(id: Kind | null) {
  return outputLeaderVariants.some((variant) => variant.id === id);
}

export function containerChoiceTitle(id: Kind) {
  return isOutputLeader(id) ? outputLeaderTitle : catalog[id].title;
}

const choiceDescriptions: Record<Kind, string> = descriptions;

export function containerChoiceDescription(id: Kind) {
  return choiceDescriptions[id];
}

function matchesChoice(
  id: Kind,
  type: ContainerType,
  family: string,
  match: ReturnType<typeof textSearch>,
) {
  if (containerType(id) !== type) return false;
  const chart = family || type === 'chart' ? chartFamily(id) : '';
  if (family && chart !== family) return false;
  const { title, group } = catalog[id];
  return match(
    [
      title,
      group,
      cardVisualType(id),
      containerTypes[type].label,
      type === 'chart' ? chart : '',
    ].join(' '),
  );
}

export function containerChoices(type: ContainerType, family: string, query: string) {
  const match = textSearch(query, { words: true, ignoreAccents: true });
  const cardsByGroup = new Map<string, Kind[]>();
  let count = 0;
  for (const id of kinds) {
    if (!matchesChoice(id, type, family, match)) continue;
    const { group } = catalog[id];
    let cards = cardsByGroup.get(group);
    if (!cards) {
      cards = [];
      cardsByGroup.set(group, cards);
    }
    cards.push(id);
    count++;
  }
  const categories = groups.flatMap((group): ContainerCategory[] => {
    const cards = cardsByGroup.get(group);
    return cards ? [{ group, cards }] : [];
  });
  return { count, categories };
}

export function containerScopeLabel(id: Kind) {
  if (isHistorical(id)) return 'Período seleccionado';
  if (catalog[id].time === 'horizon' || catalog[id].source === 'projection')
    return 'Horizonte futuro';
  return 'Estado al corte';
}

export function sharedContainerScope(cards: Kind[]) {
  const scopes = new Set(cards.map(containerScopeLabel));
  return scopes.size === 1 ? [...scopes][0] : null;
}

function grewInPlace(preview: Tile | null, previous: Tile | undefined) {
  return preview &&
    previous &&
    (preview.w !== previous.w || preview.h !== previous.h || preview.x !== previous.x)
    ? preview
    : null;
}

export function containerPreview(
  tiles: Tile[],
  from: Kind | null,
  next: Kind | null,
  changeType: boolean,
) {
  if (!from || !next) return { error: '', growth: null };
  let tile: Tile | null = defaultTile(next);
  let error = '';
  try {
    tile = replaceContainer(tiles, from, next, changeType).find((item) => item.id === next) ?? null;
  } catch (reason) {
    error = (reason as Error).message;
  }
  const previous = tiles.find((item) => item.id === from);
  return { error, growth: grewInPlace(tile, previous) };
}
