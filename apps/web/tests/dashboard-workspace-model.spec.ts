import { expect, test } from '@playwright/test';
import { cardVisualType, parseCardFilters, unavailableDomain } from '../src/analysisCardCatalog';
import { transferFilters } from '../src/analysisContainers';
import { initial } from '../src/analysisDashboardLayout';
import {
  activeDashboardFilters,
  dashboardContainerChange,
  dashboardDates,
  dashboardMetricKey,
  localDashboardFilter,
  patchDashboardFilter,
  readDashboardBookmark,
  readDashboardFilters,
} from '../src/dashboardWorkspaceModel';
import { legacyDashboardOrigin, legacyDashboardRequest } from '../src/legacyDashboardReader';

const publication = { min_date: '2022-06-02', max_date: '2026-10-28' };
const context = {
  calculation: 'publicación',
  site: ['S1', '__none__'],
  family: ['A, B', 'VW'],
  padron: ['805', '1000'],
  from: '2026-02-03',
  to: '2026-10-28',
  location: '/app/datos/panel?period=custom',
  ready: true,
};

test('dashboard periods follow the published cutoff and keep custom query dates', () => {
  const dates = (query: string) =>
    dashboardDates(readDashboardBookmark(new URLSearchParams(query)), publication);
  expect(dates('period=6m')).toEqual({ from: '2026-05-01', to: '2026-10-28' });
  expect(dates('period=12m')).toEqual({ from: '2025-11-01', to: '2026-10-28' });
  expect(dates('period=all')).toEqual({ from: '2022-06-02', to: '2026-10-28' });
  expect(dates('period=old')).toEqual({ from: '2025-11-01', to: '2026-10-28' });
  expect(dates('period=custom&dateTo=2025-10-28')).toEqual({ from: '', to: '2025-10-28' });
  expect(dashboardDates(readDashboardBookmark(new URLSearchParams()))).toEqual({
    from: '',
    to: '',
  });
  expect(dashboardMetricKey('components')).toBe('componentMetric');
  expect(dashboardMetricKey('vehicles')).toBe('vehicleMetric');
  expect(dashboardMetricKey('evolution')).toBe('evolutionMetric');
});

test('local filter edits reset only extended pages, and card replacement does not revive old filters', () => {
  const legacyScope = '["FILTRO",""]';
  expect(localDashboardFilter('outputs', {}, legacyScope)).toEqual({ componentScope: legacyScope });
  expect(localDashboardFilter('fleet', {}, legacyScope)).toEqual({});
  expect(readDashboardFilters(new URLSearchParams('cardFilters=invalid'), null).error).not.toBe('');
  expect(readDashboardFilters(new URLSearchParams(), 'invalid').error).not.toBe('');
  const local = { offset: 50, system: 'MOTOR' };
  expect(patchDashboardFilter({}, 'doc_06_identity', local, { system: '' })).toEqual({
    doc_06_identity: { offset: 0, system: '' },
  });
  expect(patchDashboardFilter({}, 'doc_06_identity', local, { offset: 75 })).toEqual({
    doc_06_identity: { offset: 75, system: 'MOTOR' },
  });
  expect(patchDashboardFilter({ outputs: local }, 'outputs', local, { system: '' })).toEqual({
    outputs: { offset: 50, system: '' },
  });
  expect(patchDashboardFilter({ outputs: local }, 'outputs', local, null)).toEqual({});
  const change = dashboardContainerChange(
    initial,
    { outputs: { condition: 'NUEVO' }, buses: { system: 'OBSOLETO' } },
    { condition: 'NUEVO' },
    'outputs',
    'buses',
    false,
  );
  expect(change.next.find(({ id }) => id === 'buses')).toEqual({ ...initial[0], id: 'buses' });
  expect(change.updated).toEqual({ buses: { condition: 'NUEVO' } });
  expect(() => dashboardContainerChange(initial, {}, {}, null, 'outputs', false)).toThrow(
    /ya está visible/,
  );
});

test('the active filter count distinguishes one selected value from empty fields', () => {
  expect(activeDashboardFilters((id) => (id === 'outputs' ? { system: '' } : {}))).toBe(0);
  expect(activeDashboardFilters((id) => (id === 'outputs' ? { system: undefined } : {}))).toBe(0);
  expect(activeDashboardFilters((id) => (id === 'repeated' ? { caseTypes: [] } : {}))).toBe(0);
  expect(activeDashboardFilters((id) => (id === 'outputs' ? { system: 'MOTOR' } : {}))).toBe(1);
  expect(
    activeDashboardFilters((id) => (id === 'repeated' ? { caseTypes: ['REPEATED'] } : {})),
  ).toBe(1);
});

test('a saved Panel URL selects only a known curated view and keeps its scope', () => {
  const bookmark = (view: string) =>
    readDashboardBookmark(
      new URLSearchParams(
        `dashboardView=${view}&analysisCalculation=publicada&site=S1&site=__none__`,
      ),
    );
  expect(bookmark('fleet').preset?.title).toBe('Flota y componentes');
  expect(bookmark('fleet').viewId).toBe('fleet');
  for (const view of ['', 'retirada', 'constructor']) {
    expect(bookmark(view)).toMatchObject({
      viewId: null,
      preset: null,
      calculation: 'publicada',
      site: ['S1', '__none__'],
    });
  }
});

test('a new card fits below the existing layout and starts with no stale local filter', () => {
  const output = initial[0];
  const cost = { ...initial[1], y: 3, h: 8 };
  const current = { outputs: { condition: 'NUEVO' }, latest: { system: 'ANTERIOR' } };
  const added = dashboardContainerChange([cost, output], current, {}, null, 'latest', false);
  expect(added.next).toEqual([cost, output, { id: 'latest', x: 0, y: 11, w: 4, h: 2 }]);
  expect(added.updated).toEqual({ outputs: { condition: 'NUEVO' } });
  expect(dashboardContainerChange([], {}, {}, null, 'latest', false).next).toEqual([
    { id: 'latest', x: 0, y: 0, w: 4, h: 2 },
  ]);
});

test('the Panel catalog distinguishes chart families and cards awaiting publication', () => {
  expect(cardVisualType('evolution')).toBe('Gráficos de columnas y líneas');
  expect(cardVisualType('components')).toBe('Gráficos de barras');
  expect(cardVisualType('preventive')).toBe('Gráficos de barras');
  expect(cardVisualType('cost')).toBe('Indicadores');
  expect(cardVisualType('doc_06_identity')).toBe('Tablas');
  expect(unavailableDomain('doc_09_states')).toBe(true);
  expect(unavailableDomain('doc_05_overdue_component_component')).toBe(false);
  expect(unavailableDomain('cost')).toBe(false);
});

test('card filters keep period, maintenance and unit scopes tied to the selected reader', () => {
  const componentScope = '["FILTRO",""]';
  expect(localDashboardFilter('doc_01_quantity', {}, componentScope)).toEqual({ componentScope });
  expect(localDashboardFilter('doc_13_buses', {}, componentScope)).toEqual({});
  const maintenance = { doc_07_vehicles: { maintenance: 'MP1' } };
  expect(parseCardFilters(JSON.stringify(maintenance))).toEqual(maintenance);
  expect(() => parseCardFilters('{"attention":{"maintenance":"MP1"}}')).toThrow('MP inválido');
  expect(() => parseCardFilters('{"doc_13_buses":{"maintenance":"MP1"}}')).toThrow('MP inválido');

  expect(
    transferFilters('doc_07_states_family', 'doc_05_overdue_component_component', { top: 10 }),
  ).toEqual({ filter: { top: 10, offset: 0 }, removed: [], kept: ['Top N'] });
  expect(transferFilters('doc_13_buses', 'doc_13_product', { unit: 'UN' }).removed).toEqual([
    'Unidad',
  ]);
  expect(transferFilters('doc_13_buses', 'demand', { unit: 'UN' }).removed).toEqual(['Unidad']);
  expect(transferFilters('doc_13_product', 'doc_13_associations', { unit: 'UN' }).filter).toEqual({
    unit: 'UN',
    offset: 0,
  });
});

test('legacy readers keep exact empty fields and monthly links clip the active period', () => {
  const filter = { system: '', unit: '', caseTypes: ['REPEATED', 'REVIEW'], horizon: 60 } as const;
  const ranking = legacyDashboardRequest(
    'components',
    context,
    { system: '', unit: '' },
    'cost',
    true,
  );
  expect(ranking.path).toBe('/analisis/panel/ranking');
  const params = new URLSearchParams(ranking.params);
  expect(params.get('system')).toBe('');
  expect(params.get('unit')).toBe('');
  expect(params.getAll('site')).toEqual(context.site);
  expect(params.get('dimension')).toBe('component');
  const projected = legacyDashboardRequest(
    'demand',
    context,
    { horizon: filter.horizon },
    'outputs',
    false,
  );
  expect(new URLSearchParams(projected.params).get('horizon')).toBe('60');
  expect(new URLSearchParams(projected.params).has('date_from')).toBe(false);
  const movement = new URL(
    legacyDashboardOrigin(
      'evolution',
      context,
      { system: '' },
      { outputsPadron: '805' },
      '2026-02',
    ),
    'http://local',
  );
  expect(movement.searchParams.get('outputsFrom')).toBe('2026-02-03');
  expect(movement.searchParams.get('outputsTo')).toBe('2026-02-28');
  expect(movement.searchParams.get('outputsExactSystem')).toBe('');
  expect(movement.searchParams.getAll('outputsPadron')).toEqual(['805']);
  const repeated = new URL(
    legacyDashboardOrigin(
      'repeated',
      context,
      { caseTypes: [...filter.caseTypes] },
      { repeatedCase: '5' },
    ),
    'http://local',
  );
  expect(repeated.pathname).toBe('/app/datos/salidas/repeticiones');
  expect(repeated.searchParams.get('repeatedCalculation')).toBe(context.calculation);
  expect(repeated.searchParams.getAll('caseType')).toEqual(filter.caseTypes);
  expect(repeated.searchParams.get('repeatedCase')).toBe('5');
});
