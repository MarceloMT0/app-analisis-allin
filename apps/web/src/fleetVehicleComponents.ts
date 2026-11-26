import type { VehicleSheetComponent } from './api';
import { textSearch } from './textSearch';

type Searchable = Pick<VehicleSheetComponent, 'component' | 'system' | 'catalog_codes'> & {
  state: string;
};
const attention = new Set(['Vencido', 'Proximo', 'Revisar']);
const statesOrder = [
  'Vencido',
  'Proximo',
  'Revisar',
  'Vigente',
  'Sin registro',
  'Sin referencia',
  'Inoperativo',
];
const stateRank = new Map(statesOrder.map((state, rank) => [state, rank]));

export const componentSystem = (system: string) => system || 'Sin sistema';

function matchesScope(item: Searchable, systems: ReadonlySet<string>, states: ReadonlySet<string>) {
  return (
    (!states.size || states.has(item.state)) &&
    (!systems.size || systems.has(componentSystem(item.system)))
  );
}

function matchingComponent(needle: string, descriptions?: Record<string, string>) {
  if (!needle.trim()) return () => true;
  const match = textSearch(needle);
  return (item: Searchable) =>
    match.fields(
      [
        item.component,
        item.system,
        ...item.catalog_codes,
        ...item.catalog_codes.map((code) => descriptions?.[code] || ''),
      ],
      true,
    );
}

function componentOrder(left: Searchable, right: Searchable) {
  return (
    (stateRank.get(left.state) ?? -1) - (stateRank.get(right.state) ?? -1) ||
    left.component.localeCompare(right.component, 'es')
  );
}

export function filterVehicleComponents<T extends Searchable>(
  items: readonly T[],
  query: string,
  systems: string[],
  states: string[],
  descriptions?: Record<string, string>,
) {
  const selectedSystems = new Set(systems);
  const selectedStates = new Set(states);
  const matches = matchingComponent(query, descriptions);
  return items
    .filter((item) => matchesScope(item, selectedSystems, selectedStates) && matches(item))
    .sort(componentOrder);
}

type Group<T> = {
  items: T[];
  attentionCount: number;
  tally: Map<string, number>;
};

function addToGroup<T extends Searchable>(groups: Map<string, Group<T>>, item: T) {
  const system = componentSystem(item.system);
  const group: Group<T> = groups.get(system) ?? { items: [], attentionCount: 0, tally: new Map() };
  group.items.push(item);
  if (attention.has(item.state)) group.attentionCount++;
  group.tally.set(item.state, (group.tally.get(item.state) ?? 0) + 1);
  groups.set(system, group);
}

export function summarizeVehicleSystems<T extends Searchable>(items: readonly T[]) {
  const grouped = new Map<string, Group<T>>();
  for (const item of items) addToGroup(grouped, item);
  return [...grouped]
    .map(([name, { items, attentionCount, tally }]) => ({
      name,
      items,
      attentionCount,
      counts: statesOrder
        .map((value) => ({ value, count: tally.get(value) ?? 0 }))
        .filter((entry) => entry.count > 0),
    }))
    .sort((a, b) => b.attentionCount - a.attentionCount || a.name.localeCompare(b.name, 'es'));
}

export function displayedVehicleComponents<T extends Searchable>(
  items: T[],
  focusedSystem: string,
  filtersActive: boolean,
) {
  if (focusedSystem) return items.filter((item) => componentSystem(item.system) === focusedSystem);
  if (filtersActive) return items;
  return items.filter((item) => attention.has(item.state));
}
