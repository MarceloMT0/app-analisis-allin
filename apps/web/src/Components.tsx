import { kilometers } from './distanceFormat';
import './styles/component-workspace.css';
import { currentFrequency } from './currentFrequency';
import { FilterToolbar } from './FilterToolbar';
import { ComponentWorkspace } from './ComponentWorkspace';
import { SummaryStrip } from './Visuals';
import {
  backToQuery,
  catalogQueryLocation,
  clearViewState,
  navigate,
  resolveRoute,
  restoreNavigationFocus,
  useLocation,
  useViewState,
} from './navigation';
import { DetailFrame } from './DetailFrame';
import { ComponentPicker } from './ComponentPicker';
import { searchHint } from './textSearch';
import { useDraft } from './NavigationGuard';
import { useComponentHistory } from './useComponentHistory';
import { observationAction, observationLocation, observationReturn } from './catalogObservations';
import { MultiSelectFilter } from './MultiSelectFilter';
import { queryParams } from './queryFilters';
import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
  type UseQueryResult,
} from '@tanstack/react-query';
import {
  AlertTriangle,
  ChevronLeft,
  ChevronRight,
  Clock3,
  History,
  LoaderCircle,
  RotateCcw,
  Search,
  Tag,
} from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import {
  ApiError,
  api,
  date,
  number,
  type ComponentDetail,
  type CodeVariantOptions,
  type CatalogObservation,
  type ComponentHistory,
  type ComponentItem,
  type ComponentPanel,
  type ComponentStatus,
  type ControlledComponentPanel,
} from './api';
import { Empty, ErrorBox } from './ui';

type View = 'components' | 'pending' | 'history';
type ComponentMode = 'controlled' | 'catalog';

const statusLabels: Record<ComponentStatus, string> = {
  correct: 'Correcto',
  pending: 'Pendiente',
  conflict: 'Conflicto',
  unclassified: 'Sin clasificar',
  corrected: 'Corregido',
};

function StatusPill({ status }: { status: ComponentStatus }) {
  return <span className={`component-status ${status}`}>{statusLabels[status]}</span>;
}

type ComponentsRoute = ReturnType<typeof resolveRoute>;
const pendingStatuses = ['pending', 'conflict', 'corrected'];
const workspaceViews = new Map<string, View>([
  ['pendientes', 'pending'],
  ['historial', 'history'],
]);

function initialComponentSort(view: View, mode: ComponentMode) {
  if (view === 'pending') return 'status';
  return mode === 'catalog' ? 'code_asc' : 'component_asc';
}

function componentQueryReturn(route: ComponentsRoute) {
  return observationReturn(route.actualParams.get('reviewReturn')) ?? catalogQueryLocation(route);
}

function focusCatalogSelection(kind: 'code' | 'component', value: string) {
  document
    .getElementById(`catalog-${kind}-${encodeURIComponent(value)}`)
    ?.focus({ preventScroll: true });
}

function selectCatalogCode(
  route: ComponentsRoute,
  changeLegacy: (value: string | null) => void,
  value: string | null,
) {
  if (route.codeDetail && value === null) {
    backToQuery(componentQueryReturn(route));
    return;
  }
  if (route.area?.id === 'catalogo' && !route.catalogDetail && value) {
    const params = new URLSearchParams(window.location.search);
    params.delete('edit_code');
    focusCatalogSelection('code', value);
    navigate(`/app/catalogo/codigos/${encodeURIComponent(value)}?${params}`, false);
  } else changeLegacy(value);
}

function selectCatalogComponent(
  route: ComponentsRoute,
  changeLegacy: (value: string | null) => void,
  value: string | null,
  system?: string,
) {
  if (route.area?.id !== 'catalogo') {
    changeLegacy(value);
    return;
  }
  if (value === null) {
    backToQuery(componentQueryReturn(route));
    return;
  }
  const params = new URLSearchParams(window.location.search);
  params.delete('edit_component');
  params.delete('edit_code');
  params.set('entity_component', value);
  if (system) params.set('entity_system', system);
  else params.delete('entity_system');
  if (!route.catalogDetail) focusCatalogSelection('component', value);
  navigate(
    `/app/catalogo/componentes/detalle?${params}`,
    false,
    route.catalogDetail,
    route.catalogDetail,
  );
}

function useComponentSelection(route: ComponentsRoute) {
  const [legacyCode, setLegacyCode] = useViewState<string | null>('edit_code', null);
  const [legacyComponent, setLegacyComponent] = useViewState<string | null>('edit_component', null);
  return {
    code: route.codeDetail ? route.params.get('edit_code') : legacyCode,
    component: route.catalogDetail ? route.params.get('edit_component') : legacyComponent,
    setCode: (value: string | null) => selectCatalogCode(route, setLegacyCode, value),
    setComponent: (value: string | null, system?: string) =>
      selectCatalogComponent(route, setLegacyComponent, value, system),
  };
}

type ComponentSelection = ReturnType<typeof useComponentSelection>;

function legacyComponentFilters(
  route: ComponentsRoute,
  view: View,
  selectedCode: string | null,
  status: string[],
) {
  const keys = ['family', 'frequencyFamily'];
  if (selectedCode) keys.push('codeTab');
  if (route.unclassified) keys.push('status');
  else if (view === 'pending' && status.some((value) => !pendingStatuses.includes(value))) {
    keys.push('status', 'offset');
  }
  return keys.filter((key) => route.actualParams.has(key));
}

function useComponentFilters(
  route: ComponentsRoute,
  view: View,
  mode: ComponentMode,
  selectedCode: string | null,
) {
  const [query, setQuery] = useViewState('query', '');
  const [debouncedQuery, setDebouncedQuery] = useState(query);
  const [component, setComponent] = useViewState<string[]>('component', []);
  const [system, setSystem] = useViewState<string[]>('system', []);
  const [status, setStatus] = useViewState<string[]>('status', []);
  const [activity, setActivity] = useViewState('activity', 'active');
  const sortDefault = initialComponentSort(view, mode);
  const [sort, setSort] = useViewState('sort', sortDefault);
  const [offset, setOffset] = useViewState('offset', 0);
  useEffect(() => {
    const keys = legacyComponentFilters(route, view, selectedCode, status);
    if (keys.length) clearViewState(keys);
  }, [route.base, route.actualParams.toString(), selectedCode, route.unclassified, view]);
  useEffect(() => {
    const timeout = window.setTimeout(() => setDebouncedQuery(query), 300);
    return () => window.clearTimeout(timeout);
  }, [query]);

  function clear() {
    setQuery('');
    setActivity('active');
    setComponent([]);
    setSystem([]);
    setStatus([]);
    setSort(sortDefault);
    setOffset(0);
  }

  return {
    query,
    setQuery,
    debouncedQuery,
    component,
    setComponent,
    system,
    setSystem,
    status,
    setStatus,
    activity,
    setActivity,
    sort,
    setSort,
    offset,
    setOffset,
    clear,
    resetOffset: () => setOffset(0),
  };
}

type ComponentListFilters = ReturnType<typeof useComponentFilters>;

function codeStatuses(unclassified: boolean, pending: boolean, status: string[]) {
  if (unclassified) return ['unclassified'];
  return pending ? status.filter((value) => pendingStatuses.includes(value)) : status;
}

function codeReadParameters(filters: ComponentListFilters, view: View, unclassified: boolean) {
  const pending = view === 'pending';
  const { sort, offset, debouncedQuery, activity, component, system, status } = filters;
  const params = queryParams({ sort, offset: String(offset), limit: pending ? '30' : '50' });
  if (debouncedQuery) params.set('query', debouncedQuery);
  params.set('activity', activity);
  component.forEach((value) => params.append('component', value));
  system.forEach((value) => params.append('system', value));
  if (pending && !unclassified) params.set('observations_only', 'true');
  codeStatuses(unclassified, pending, status).forEach((value) => params.append('status', value));
  return params;
}

function useCatalogCodes(
  filters: ComponentListFilters,
  view: View,
  unclassified: boolean,
  enabled: boolean,
) {
  const { debouncedQuery, component, system, status, activity, sort, offset } = filters;
  const params = codeReadParameters(filters, view, unclassified);
  return useQuery({
    queryKey: [
      'components',
      debouncedQuery,
      component,
      system,
      status,
      activity,
      sort,
      offset,
      view,
      unclassified,
    ],
    queryFn: ({ signal }) => api<ComponentPanel>(`/componentes?${params}`, { signal }),
    placeholderData: keepPreviousData,
    staleTime: 30_000,
    enabled,
  });
}

function controlledReadParameters({ sort, offset, debouncedQuery, system }: ComponentListFilters) {
  const params = queryParams({
    sort: sort.startsWith('component') || sort === 'codes_desc' ? sort : 'component_asc',
    offset: String(offset),
    limit: '50',
  });
  if (debouncedQuery) params.set('query', debouncedQuery);
  system.forEach((value) => params.append('system', value));
  return params;
}

function useControlledComponents(filters: ComponentListFilters, enabled: boolean) {
  const { debouncedQuery, system, sort, offset } = filters;
  const params = controlledReadParameters(filters);
  return useQuery({
    queryKey: ['controlled-components', debouncedQuery, system, sort, offset],
    queryFn: ({ signal }) =>
      api<ControlledComponentPanel>(`/componentes/agrupados?${params}`, { signal }),
    placeholderData: keepPreviousData,
    staleTime: 30_000,
    enabled,
  });
}

function ComponentReadPage({
  data,
  filters,
  limit,
  searching,
}: {
  data?: { total: number };
  filters: ComponentListFilters;
  limit: number;
  searching: boolean;
}) {
  return (
    data && (
      <ComponentPagination
        offset={filters.offset}
        limit={limit}
        total={data.total}
        searching={searching}
        setOffset={filters.setOffset}
      />
    )
  );
}

function ControlledComponentList({
  panel,
  filters,
  open,
}: {
  panel: ReturnType<typeof useControlledComponents>;
  filters: ComponentListFilters;
  open: ComponentSelection['setComponent'];
}) {
  const searching = filters.query !== filters.debouncedQuery || panel.isFetching;
  return (
    <div className="component-section">
      <ControlledComponentFilters {...filters} data={panel.data} searching={searching} />
      <ComponentSearchRegion searching={searching}>
        <ControlledComponentResults panel={panel} open={open} />
      </ComponentSearchRegion>
      <ComponentReadPage data={panel.data} filters={filters} limit={50} searching={searching} />
    </div>
  );
}

const catalogViews = {
  normal: { empty: 'No encontramos componentes' },
  unclassified: {
    title: 'Códigos por clasificar',
    description: 'Códigos sin componente controlado asignado.',
    empty: 'No hay códigos por clasificar con estos filtros',
  },
  observations: {
    title: 'Con observaciones',
    description:
      'Códigos clasificados con advertencias. Abre una observación para revisar su origen o corregirla.',
    empty: 'No hay observaciones con estos filtros',
  },
};

function CatalogReviewIntro({
  panel,
  unclassified,
}: {
  panel?: ComponentPanel;
  unclassified: boolean;
}) {
  const view = unclassified ? catalogViews.unclassified : catalogViews.observations;
  return (
    <>
      <div className="component-section-heading">
        <div>
          <h2>{view.title}</h2>
          <p>{view.description}</p>
        </div>
      </div>
      {panel && <CatalogReviewSummary panel={panel} unclassified={unclassified} />}
    </>
  );
}

function CatalogReviewSummary({
  panel,
  unclassified,
}: {
  panel: ComponentPanel;
  unclassified: boolean;
}) {
  const count = unclassified
    ? panel.unclassified_total
    : (panel.observation_total ?? panel.review_total);
  return (
    <SummaryStrip
      label="Resumen de componentes"
      items={[
        {
          label: unclassified ? 'sin clasificar' : 'con observaciones',
          icon: unclassified ? Tag : AlertTriangle,
          value: number(count),
          tone: 'attention',
        },
        { label: 'en esta consulta', icon: Search, value: number(panel.total) },
      ]}
    />
  );
}

function goToObservation(item: ComponentItem, observation: CatalogObservation) {
  navigate(
    observationLocation(item, observation, window.location.pathname + window.location.search),
    false,
  );
}

function ShowInactiveCodes({ filters }: { filters: ComponentListFilters }) {
  return (
    <label className="cw-inactive-filter">
      <input
        type="checkbox"
        checked={filters.activity === 'all'}
        onChange={(event) => {
          filters.setActivity(event.target.checked ? 'all' : 'active');
          filters.resetOffset();
        }}
      />
      Ver inactivos
    </label>
  );
}

function visibleCatalogCodes(items: ComponentItem[] | undefined, unclassified: boolean) {
  return unclassified ? items?.filter((item) => item.status === 'unclassified') : items;
}

function CatalogCodeList({
  panel,
  filters,
  mode,
  open,
}: {
  panel: ReturnType<typeof useCatalogCodes>;
  filters: ComponentListFilters;
  mode: keyof typeof catalogViews;
  open: ComponentSelection['setCode'];
}) {
  const pending = mode !== 'normal';
  const unclassified = mode === 'unclassified';
  const items = panel.data?.items;
  const searching = filters.query !== filters.debouncedQuery || panel.isFetching;
  return (
    <div className="component-section">
      {pending && <CatalogReviewIntro panel={panel.data} unclassified={unclassified} />}
      <ComponentFilters
        {...filters}
        data={panel.data}
        pendingOnly={pending}
        unclassifiedOnly={unclassified}
        searching={searching}
      />
      <ComponentSearchRegion
        searching={searching}
        label={pending ? 'Cargando pendientes…' : undefined}
      >
        {!pending && <ShowInactiveCodes filters={filters} />}
        <ComponentResults
          panel={panel}
          items={visibleCatalogCodes(items, unclassified)}
          open={open}
          onObservation={mode === 'observations' ? goToObservation : undefined}
          emptyTitle={catalogViews[mode].empty}
        />
      </ComponentSearchRegion>
      <ComponentReadPage
        data={panel.data}
        filters={filters}
        limit={pending ? 30 : 50}
        searching={searching}
      />
    </div>
  );
}

function ComponentHistoryRoute({ onSaved }: { onSaved: (message: string) => void }) {
  const client = useQueryClient();
  const history = useComponentHistory(true);
  return (
    <ComponentHistoryView
      history={history.entries}
      error={history.error}
      pending={history.isPending}
      hasMore={history.hasNextPage}
      loadingMore={history.isFetchingNextPage}
      loadMore={() => void history.fetchNextPage()}
      retry={() => void history.refetch()}
      onSaved={(message) => {
        onSaved(message);
        void client.invalidateQueries({ queryKey: ['components'] });
      }}
    />
  );
}

function ComponentSelections({
  route,
  selection,
  panel,
  controlled,
  onSaved,
}: {
  route: ComponentsRoute;
  selection: ComponentSelection;
  panel?: ComponentPanel;
  controlled?: ControlledComponentPanel;
  onSaved: (message: string) => void;
}) {
  const client = useQueryClient();
  const { code, component, setCode, setComponent } = selection;
  function savedCode(message: string) {
    onSaved(message);
    for (const queryKey of [
      ['components'],
      ['components-history'],
      ['component-detail', code],
      ['controlled-component-detail'],
      ['controlled-components'],
      ['compatibility'],
    ])
      void client.invalidateQueries({ queryKey });
  }
  function savedComponent(message: string) {
    onSaved(message);
    for (const queryKey of [
      ['components'],
      ['controlled-components'],
      ['component-family-plans'],
      ['components-history'],
    ])
      void client.invalidateQueries({ queryKey });
  }
  return (
    <>
      {code && (
        <ComponentEditor
          page={route.codeDetail}
          code={code}
          panel={panel}
          onClose={() => setCode(null)}
          onSaved={savedCode}
        />
      )}
      {component && (
        <ComponentWorkspace
          key={component}
          page={route.catalogDetail}
          expectedSystem={route.actualParams.get('entity_system')}
          component={component}
          panel={controlled}
          onRenamed={setComponent}
          onCode={setCode}
          onClose={() => setComponent(null)}
          onSaved={savedComponent}
        />
      )}
    </>
  );
}

function catalogListMode(view: View, unclassified: boolean): keyof typeof catalogViews {
  if (view !== 'pending') return 'normal';
  return unclassified ? 'unclassified' : 'observations';
}

function componentView(route: ComponentsRoute): { view: View; mode: ComponentMode } {
  const section = route.view?.[0] || '';
  return {
    view: workspaceViews.get(section) || 'components',
    mode: section === 'codigos' ? 'catalog' : 'controlled',
  };
}

function visibleComponentList(route: ComponentsRoute, view: View, mode: ComponentMode) {
  if (route.catalogDetail || route.codeDetail || view === 'history') return null;
  if (view === 'components' && mode === 'controlled') return 'controlled';
  return catalogListMode(view, route.unclassified);
}

export function Components({ onSaved }: { onSaved: (message: string) => void }) {
  const route = resolveRoute(useLocation());
  const { view, mode } = componentView(route);
  const selection = useComponentSelection(route);
  const filters = useComponentFilters(route, view, mode, selection.code);
  const listing = visibleComponentList(route, view, mode);
  const grouped = listing === 'controlled';
  const panel = useCatalogCodes(filters, view, route.unclassified, Boolean(listing) && !grouped);
  const controlled = useControlledComponents(filters, grouped);
  return (
    <section className="components-view" aria-label="Gestión de componentes">
      {listing &&
        (grouped ? (
          <ControlledComponentList
            panel={controlled}
            filters={filters}
            open={selection.setComponent}
          />
        ) : (
          <CatalogCodeList
            panel={panel}
            filters={filters}
            mode={listing}
            open={selection.setCode}
          />
        ))}
      {view === 'history' && <ComponentHistoryRoute onSaved={onSaved} />}
      <ComponentSelections
        route={route}
        selection={selection}
        panel={panel.data}
        controlled={controlled.data}
        onSaved={onSaved}
      />
    </section>
  );
}

const emptyCatalogLists = { components: [], systems: [], statuses: [] };

function catalogStatusOptions(statuses: ComponentPanel['statuses'], pending: boolean) {
  if (!pending) return statuses;
  return statuses.filter((option) => pendingStatuses.includes(option.value));
}

function ComponentFilters({
  data,
  query,
  setQuery,
  component,
  setComponent,
  system,
  setSystem,
  status,
  setStatus,
  sort,
  setSort,
  clear,
  resetOffset,
  searching,
  pendingOnly = false,
  unclassifiedOnly = false,
}: {
  data?: ComponentPanel;
  query: string;
  setQuery: (value: string) => void;
  component: string[];
  setComponent: (value: string[]) => void;
  system: string[];
  setSystem: (value: string[]) => void;
  status: string[];
  setStatus: (value: string[]) => void;
  sort: string;
  setSort: (value: string) => void;
  clear: () => void;
  resetOffset: () => void;
  searching?: boolean;
  pendingOnly?: boolean;
  unclassifiedOnly?: boolean;
}) {
  const options = data ?? emptyCatalogLists;
  function update<T>(setter: (value: T) => void, value: T) {
    setter(value);
    resetOffset();
  }
  return (
    <FilterToolbar className="component-filters">
      <label className="component-search">
        Buscar
        <span className="input-icon">
          <Search size={17} />
          <input
            aria-label="Buscar componente por código o descripción ERP"
            title={searchHint}
            placeholder="Código o descripción ERP…"
            value={query}
            onChange={(event) => update(setQuery, event.target.value)}
          />
          {searching && <LoaderCircle className="component-search-spinner" aria-hidden="true" />}
        </span>
      </label>
      <MultiSelectFilter
        label="Componente"
        emptyLabel="Todos"
        options={options.components.map((value) => ({ value, label: value }))}
        selected={component}
        onChange={(values) => update(setComponent, values)}
      />
      <MultiSelectFilter
        label="Sistema"
        emptyLabel="Todos"
        options={options.systems.map((value) => ({ value, label: value }))}
        selected={system}
        onChange={(values) => update(setSystem, values)}
      />
      {!unclassifiedOnly && (
        <MultiSelectFilter
          label="Estado"
          emptyLabel="Todos"
          options={catalogStatusOptions(options.statuses, pendingOnly)}
          selected={status}
          onChange={(values) => update(setStatus, values)}
        />
      )}
      <label>
        Ordenar
        <select value={sort} onChange={(event) => update(setSort, event.target.value)}>
          <option value="status">Prioridad de revisión</option>
          <option value="code_asc">Código: A a Z</option>
          <option value="code_desc">Código: Z a A</option>
        </select>
      </label>
      <button className="text-button component-clear" onClick={clear}>
        Limpiar
      </button>
    </FilterToolbar>
  );
}

function ControlledComponentFilters({
  data,
  query,
  setQuery,
  system,
  setSystem,
  sort,
  setSort,
  clear,
  resetOffset,
  searching,
}: {
  data?: ControlledComponentPanel;
  query: string;
  setQuery: (value: string) => void;
  system: string[];
  setSystem: (value: string[]) => void;
  sort: string;
  setSort: (value: string) => void;
  clear: () => void;
  resetOffset: () => void;
  searching: boolean;
}) {
  function update(setter: (value: string) => void, value: string) {
    setter(value);
    resetOffset();
  }
  return (
    <FilterToolbar className="component-filters controlled-component-filters">
      <label className="component-search">
        Buscar
        <span className="input-icon">
          <Search size={17} />
          <input
            aria-label="Buscar componente controlado o código"
            title={searchHint}
            placeholder="Componente o código…"
            value={query}
            onChange={(event) => update(setQuery, event.target.value)}
          />
          {searching && <LoaderCircle className="component-search-spinner" aria-hidden="true" />}
        </span>
      </label>
      <MultiSelectFilter
        label="Sistema"
        emptyLabel="Todos"
        options={(data?.systems ?? []).map((value) => ({ value: value, label: value }))}
        selected={system}
        onChange={(values) => {
          setSystem(values);
          resetOffset();
        }}
      />
      <label>
        Ordenar
        <select value={sort} onChange={(event) => update(setSort, event.target.value)}>
          <option value="component_asc">Componente: A a Z</option>
          <option value="component_desc">Componente: Z a A</option>
          <option value="codes_desc">Mayor cantidad de códigos</option>
        </select>
      </label>
      <button className="text-button component-clear" onClick={clear}>
        Limpiar
      </button>
    </FilterToolbar>
  );
}

function ComponentPagination({
  offset,
  limit,
  total,
  searching,
  setOffset,
}: {
  offset: number;
  limit: number;
  total: number;
  searching: boolean;
  setOffset: (value: number) => void;
}) {
  return (
    <nav className="pagination component-pagination" aria-label="Páginas del catálogo">
      <span aria-live="polite">
        {searching
          ? 'Buscando…'
          : total
            ? `${offset + 1}–${Math.min(offset + limit, total)} de ${number(total)}`
            : '0 resultados'}
      </span>
      <div>
        <button
          className="button secondary"
          disabled={searching || offset === 0}
          onClick={() => setOffset(Math.max(0, offset - limit))}
        >
          <ChevronLeft size={16} aria-hidden="true" /> Anterior
        </button>
        <button
          className="button secondary"
          disabled={searching || offset + limit >= total}
          onClick={() => setOffset(offset + limit)}
        >
          Siguiente <ChevronRight size={16} aria-hidden="true" />
        </button>
      </div>
    </nav>
  );
}

function ComponentSearchRegion({
  searching,
  label = 'Buscando componentes…',
  children,
}: {
  searching: boolean;
  label?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="component-search-region">
      {searching && (
        <div className="component-search-progress" role="status" aria-live="polite">
          <LoaderCircle size={16} aria-hidden="true" />
          {label}
        </div>
      )}
      <div
        className={searching ? 'component-search-results is-searching' : 'component-search-results'}
        aria-busy={searching}
      >
        {children}
      </div>
    </div>
  );
}

type ControlledGroup = ControlledComponentPanel['items'][number];

function controlledSystem(group: ControlledGroup) {
  return group.system || (group.systems.length === 1 ? group.systems[0] : undefined);
}

function ControlledFamilies({ families }: { families: string[] }) {
  if (!families.length) return 'Sin uso en plan';
  return (
    <>
      <strong>{families.slice(0, 2).join(' · ')}</strong>
      {families.length > 2 && <small>+{families.length - 2} familias</small>}
    </>
  );
}

function ControlledComponentRow({
  group,
  open,
}: {
  group: ControlledGroup;
  open: (component: string, system?: string) => void;
}) {
  return (
    <tr className="clickable-row" onClick={() => open(group.component, controlledSystem(group))}>
      <td>
        <button
          id={`catalog-component-${encodeURIComponent(group.component)}`}
          className="component-code"
          type="button"
        >
          {group.component}
        </button>
        {group.issues[0] && <em>{group.issues[0]}</em>}
      </td>
      <td>{group.system || `${group.systems.length} sistemas`}</td>
      <td>
        <strong>{number(group.codes.length)}</strong>
        <small>{group.codes.slice(0, 3).join(' · ')}</small>
      </td>
      <td>
        <ControlledFamilies families={group.families} />
      </td>
      <td>
        <button
          className="icon-button"
          type="button"
          aria-label={`Abrir componente ${group.component}`}
        >
          <ChevronRight size={18} />
        </button>
      </td>
    </tr>
  );
}

function ControlledComponentResults({
  panel,
  open,
}: {
  panel: UseQueryResult<ControlledComponentPanel, Error>;
  open: (component: string, system?: string) => void;
}) {
  useEffect(restoreNavigationFocus, [panel.data]);
  if (panel.error) return <ErrorBox error={panel.error} retry={() => void panel.refetch()} />;
  if (panel.isPending) return <Empty title="Cargando componentes controlados…" />;
  if (!panel.data?.items.length) {
    return (
      <Empty title="No encontramos componentes controlados">Prueba cambiando los filtros.</Empty>
    );
  }
  return (
    <div className="table-scroll component-table-wrap">
      <table className="component-table controlled-component-table">
        <thead>
          <tr>
            <th>Componente controlado</th>
            <th>Sistema</th>
            <th>Códigos asociados</th>
            <th>Familias</th>
            <th>
              <span className="sr-only">Abrir</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {panel.data.items.map((group) => (
            <ControlledComponentRow key={group.component} group={group} open={open} />
          ))}
        </tbody>
      </table>
    </div>
  );
}

type SelectObservation = (item: ComponentItem, observation: CatalogObservation) => void;

function RowMovements({ item }: { item: ComponentItem }) {
  if (!item.erp_description) return null;
  return (
    <small className="component-erp-evidence">
      {number(item.erp_movement_count)} movimientos
      {item.erp_last_movement_date ? ` · última salida ${date(item.erp_last_movement_date)}` : ''}
      {item.erp_description_variants > 1
        ? ` · ${number(item.erp_description_variants)} descripciones`
        : ''}
    </small>
  );
}

function ObservationLink({
  item,
  observation,
  index,
  select,
}: {
  item: ComponentItem;
  observation: CatalogObservation;
  index: number;
  select: SelectObservation;
}) {
  const origin = window.location.pathname + window.location.search;
  return (
    <li>
      <a
        id={`catalog-issue-${encodeURIComponent(item.code)}-${index}`}
        href={observationLocation(item, observation, origin)}
        onClick={(event) => {
          event.stopPropagation();
          if ([event.ctrlKey, event.metaKey, event.shiftKey, event.altKey].some(Boolean)) return;
          event.preventDefault();
          select(item, observation);
        }}
      >
        {observation.message}
        {observation.family ? ` · ${observation.family}` : ''} — {observationAction(observation)}
      </a>
    </li>
  );
}

function RowObservations({ item, select }: { item: ComponentItem; select?: SelectObservation }) {
  const observations = item.observations;
  if (!select || !observations?.length) return item.issues[0] ? <em>{item.issues[0]}</em> : null;
  return (
    <ul className="catalog-observation-links" aria-label={`Observaciones de ${item.code}`}>
      {observations.map((observation, index) => (
        <ObservationLink
          item={item}
          observation={observation}
          index={index}
          select={select}
          key={`${observation.kind}-${index}`}
        />
      ))}
    </ul>
  );
}

function openComponentResult(
  item: ComponentItem,
  open: (code: string) => void,
  observe?: SelectObservation,
) {
  const first = item.observations?.[0];
  if (observe && first) observe(item, first);
  else open(item.code);
}

function ComponentResultRow({
  item,
  open,
  onObservation,
}: {
  item: ComponentItem;
  open: (code: string) => void;
  onObservation?: SelectObservation;
}) {
  return (
    <tr className="clickable-row" onClick={() => openComponentResult(item, open, onObservation)}>
      <td>
        <button
          id={`catalog-code-${encodeURIComponent(item.code)}`}
          className="component-code component-description-title"
          type="button"
        >
          {item.erp_description || item.erp_name || 'Sin descripción'}
        </button>
        <small className="component-erp-code">{item.code}</small>
        <RowMovements item={item} />
        <RowObservations item={item} select={onObservation} />
      </td>
      <td>{item.effective_component || 'Sin clasificar'}</td>
      <td>{item.effective_system || '—'}</td>
      <td>{item.families.length ? `${item.families.length} familias` : 'Sin uso en plan'}</td>
      <td>{currentFrequency(item)}</td>
      <td>
        {item.is_active === false ? (
          <span className="cw-use-badge">Inactivo</span>
        ) : (
          <StatusPill status={item.status} />
        )}
      </td>
      <td>
        <button className="icon-button" type="button" aria-label={`Revisar código ${item.code}`}>
          <ChevronRight size={18} />
        </button>
      </td>
    </tr>
  );
}

function ComponentResults({
  panel,
  items,
  open,
  emptyTitle,
  onObservation,
}: {
  panel: UseQueryResult<ComponentPanel, Error>;
  items?: ComponentItem[];
  open: (code: string) => void;
  emptyTitle: string;
  onObservation?: (item: ComponentItem, observation: CatalogObservation) => void;
}) {
  useEffect(restoreNavigationFocus, [panel.data]);
  if (panel.error) return <ErrorBox error={panel.error} retry={() => void panel.refetch()} />;
  if (panel.isPending) return <Empty title="Cargando componentes…" />;
  if (!items?.length) return <Empty title={emptyTitle}>Prueba cambiando los filtros.</Empty>;
  return (
    <div className="table-scroll component-table-wrap">
      <table className="component-table">
        <thead>
          <tr>
            <th>Descripción / código ERP</th>
            <th>Componente controlado</th>
            <th>Sistema</th>
            <th>Familias</th>
            <th>Frecuencia</th>
            <th>Estado</th>
            <th>
              <span className="sr-only">Abrir</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <ComponentResultRow
              key={item.code}
              item={item}
              open={open}
              onObservation={onObservation}
            />
          ))}
        </tbody>
      </table>
    </div>
  );
}

type ComponentEditorProps = {
  code: string;
  panel?: ComponentPanel;
  onClose: () => void;
  onSaved: (message: string) => void;
  page?: boolean;
};

function useCodeReads(code: string) {
  const choices = useQuery({
    queryKey: ['components', 'classification-options'],
    queryFn: ({ signal }) => api<ComponentPanel>('/componentes?activity=all&limit=1', { signal }),
    staleTime: 60_000,
  });
  const detail = useQuery({
    queryKey: ['component-detail', code],
    queryFn: ({ signal }) =>
      api<ComponentDetail>(`/componentes/${encodeURIComponent(code)}`, { signal }),
  });
  return { choices, detail };
}
type CodeReads = ReturnType<typeof useCodeReads>;

function classificationSystem(systems: string[], system: string) {
  if (systems.length === 1) return systems[0];
  return systems.length && !systems.includes(system) ? '' : system;
}

function variantLookupAllowed(
  reads: CodeReads,
  component: string,
  systems: string[],
  system: string,
) {
  return Boolean(
    reads.detail.data && reads.choices.data && component.trim() && (!systems.length || system),
  );
}

function useCodeVariant(code: string, component: string, system: string, enabled: boolean) {
  const scope = JSON.stringify([code, component, system]);
  const [choice, setChoice] = useState<{ scope: string; id: string } | null>(null);
  const query = useQuery({
    queryKey: ['code-classification-variants', code, component, system],
    queryFn: ({ signal }) =>
      api<CodeVariantOptions>(
        `/componentes/${encodeURIComponent(code)}/clasificacion-variantes?${new URLSearchParams({ component, system })}`,
        { signal },
      ),
    enabled,
  });
  const current = query.data?.current_variant_id ?? '';
  const selected = choice?.scope === scope ? choice : null;
  const id = selected ? selected.id : current;
  return {
    query,
    id,
    changed: Boolean(selected && id !== current),
    explicit: Boolean(selected?.id),
    selected: query.data?.variants.find((variant) => variant.id === id),
    reset: () => setChoice(null),
    change: (id: string) => setChoice({ scope, id }),
  };
}

function useClassificationSeed(
  code: string,
  data: ComponentDetail | undefined,
  reset: (item: ComponentItem) => void,
) {
  const item = data?.item;
  useEffect(() => {
    if (item) reset(item);
  }, [
    code,
    data?.classification_id,
    item?.classification_version,
    item?.effective_component,
    item?.effective_system,
  ]);
}

function useClassificationDraft(code: string, reads: CodeReads) {
  const [component, setComponent] = useState('');
  const [system, setSystem] = useState('');
  const componentSystems = reads.choices.data?.component_systems?.[component] ?? [];
  const resolved = classificationSystem(componentSystems, system);
  const variant = useCodeVariant(
    code,
    component,
    resolved,
    variantLookupAllowed(reads, component, componentSystems, resolved),
  );
  useClassificationSeed(code, reads.detail.data, (item) => {
    variant.reset();
    setComponent(item.effective_component || '');
    setSystem(item.effective_system || '');
  });

  function chooseComponent(value: string) {
    variant.reset();
    setComponent(value);
    setSystem('');
  }

  function chooseSystem(value: string) {
    variant.reset();
    setSystem(value);
  }

  return { component, system: resolved, componentSystems, variant, chooseComponent, chooseSystem };
}

type Classifier = ReturnType<typeof useClassificationDraft>;

function classificationModified(model: Classifier, item?: ComponentItem) {
  if (!item) return false;
  return (
    model.component !== (item.effective_component || '') ||
    model.system !== (item.effective_system || '') ||
    model.variant.changed
  );
}

function variantAssignment(variant: Classifier['variant']) {
  if (!variant.changed) return {};
  return {
    variant_assignment: {
      variant_id: variant.selected?.id ?? null,
      variant_expected_version: variant.selected?.version ?? null,
      expected_version: variant.query.data?.policy_version ?? null,
    },
  };
}

function saveClassification(code: string, model: Classifier, item?: ComponentItem) {
  return api<ComponentDetail>(`/componentes/${encodeURIComponent(code)}/correccion`, {
    method: 'POST',
    body: JSON.stringify({
      component: model.component,
      system: model.system,
      // Preserve links hidden from the classification editor.
      equivalent_codes: item?.equivalent_codes ?? [],
      expected_version: item?.classification_version,
      ...variantAssignment(model.variant),
      recalculate: true,
    }),
  });
}

function useSaveClassification(props: ComponentEditorProps, reads: CodeReads, model: Classifier) {
  const client = useQueryClient();
  const item = reads.detail.data?.item;
  const clearDraft = useDraft(classificationModified(model, item), Boolean(props.page));
  return useMutation({
    mutationFn: () => saveClassification(props.code, model, item),
    onSuccess: (value) => {
      clearDraft();
      client.setQueryData(['component-detail', props.code], value);
      props.onSaved('Corrección guardada.');
      props.onClose();
    },
  });
}

function canSaveClassification(
  choices: CodeReads['choices'],
  { component, system, componentSystems, variant }: Classifier,
) {
  if (!choices.data || !variant.query.data || !component.trim()) return false;
  if (componentSystems.length && !system.trim()) return false;
  return !variant.id || Boolean(variant.selected);
}

function classificationTitle(detail?: ComponentDetail) {
  return (
    detail?.item.erp_description ||
    detail?.erp_descriptions?.[0]?.description ||
    detail?.item.erp_name ||
    'Código ERP'
  );
}

function systemHelp(choices: CodeReads['choices'], count: number) {
  if (choices.isPending) return 'Consultando los sistemas del componente…';
  if (choices.error && !choices.data)
    return 'No se pudieron consultar los sistemas. Reintenta la carga.';
  if (count === 1) return 'Sistema del componente, completado automáticamente.';
  if (count > 1) return 'El componente tiene varios sistemas. Elige uno para guardar.';
  return 'Este componente no tiene sistema. Puedes guardar el campo vacío.';
}

function ClassificationSystemInput({
  model,
  loading,
  busy,
}: {
  model: Classifier;
  loading: boolean;
  busy: boolean;
}) {
  const { componentSystems, system, chooseSystem } = model;
  const disabled = busy || loading;
  if (componentSystems.length > 1) {
    return (
      <select
        id="classification-system"
        value={system}
        disabled={disabled}
        aria-describedby="classification-system-help"
        onChange={(event) => chooseSystem(event.target.value)}
      >
        <option value="">Selecciona un sistema</option>
        {componentSystems.map((value) => (
          <option key={value} value={value}>
            {value}
          </option>
        ))}
      </select>
    );
  }
  return (
    <input
      id="classification-system"
      list="system-options"
      value={system}
      readOnly={componentSystems.length === 1}
      disabled={disabled}
      placeholder={loading ? 'Cargando sistemas…' : 'Sin sistema (opcional)'}
      aria-describedby="classification-system-help"
      onChange={(event) => chooseSystem(event.target.value.toUpperCase())}
    />
  );
}

function ClassificationSystemField({
  model,
  choices,
  systems,
  busy,
}: {
  model: Classifier;
  choices: CodeReads['choices'];
  systems: string[];
  busy: boolean;
}) {
  return (
    <div className="code-system-field">
      <label htmlFor="classification-system">Sistema</label>
      <ClassificationSystemInput model={model} loading={choices.isPending} busy={busy} />
      <datalist id="system-options">
        {systems.map((value) => (
          <option key={value} value={value} />
        ))}
      </datalist>
      <span id="classification-system-help" className="cw-caption" role="status">
        {systemHelp(choices, model.componentSystems.length)}
      </span>
    </div>
  );
}

function ClassificationVariantField({
  variant,
  busy,
}: {
  variant: Classifier['variant'];
  busy: boolean;
}) {
  const { query, id, explicit } = variant;
  const choices = query.data?.variants ?? [];
  if (!choices.length && !explicit) return null;
  return (
    <div className="code-system-field">
      <label htmlFor="classification-variant">Variante</label>
      <select
        id="classification-variant"
        value={id}
        disabled={busy || query.isFetching}
        aria-describedby="classification-variant-help"
        onChange={(event) => variant.change(event.target.value)}
      >
        <option value="">Sin variante</option>
        {choices.map((value) => (
          <option key={value.id} value={value.id}>
            {value.name}
          </option>
        ))}
      </select>
      <span id="classification-variant-help" className="cw-caption">
        Opcional. Se guardará junto con la clasificación del código.
      </span>
    </div>
  );
}

function classificationChoiceLists(primary?: ComponentPanel, retained?: ComponentPanel) {
  return {
    components: primary?.components ?? retained?.components ?? emptyCatalogLists.components,
    systems: primary?.systems ?? retained?.systems ?? emptyCatalogLists.systems,
  };
}

function ClassificationChoices({
  model,
  choices,
  panel,
  busy,
}: {
  model: Classifier;
  choices: CodeReads['choices'];
  panel?: ComponentPanel;
  busy: boolean;
}) {
  const options = classificationChoiceLists(choices.data, panel);
  const variants = model.variant.query;
  return (
    <section aria-label="Clasificación del código">
      <div className="cw-fields code-classification-fields">
        <ComponentPicker
          value={model.component}
          options={options.components}
          loading={choices.isPending}
          error={choices.error}
          disabled={busy}
          onChange={model.chooseComponent}
          retry={() => void choices.refetch()}
        />
        <ClassificationSystemField
          model={model}
          choices={choices}
          systems={options.systems}
          busy={busy}
        />
        <ClassificationVariantField variant={model.variant} busy={busy} />
      </div>
      {variants.isFetching && (
        <p className="cw-caption" role="status">
          Consultando variantes del componente…
        </p>
      )}
      {variants.error && <ErrorBox error={variants.error} retry={() => void variants.refetch()} />}
    </section>
  );
}

function ClassificationSaveBar({
  save,
  ready,
  close,
}: {
  save: ReturnType<typeof useSaveClassification>;
  ready: boolean;
  close: () => void;
}) {
  return (
    <>
      {save.error && <ErrorBox error={save.error} />}
      <div className="cw-save-bar">
        <button className="button secondary" disabled={save.isPending} onClick={close}>
          Cancelar
        </button>
        <button
          className="button primary"
          disabled={!ready || save.isPending}
          onClick={() => save.mutate()}
        >
          {save.isPending ? 'Guardando…' : 'Guardar'}
        </button>
      </div>
    </>
  );
}

function CodeEditorContent({
  model,
  reads,
  props,
  save,
}: {
  model: Classifier;
  reads: CodeReads;
  props: ComponentEditorProps;
  save: ReturnType<typeof useSaveClassification>;
}) {
  const { detail, choices } = reads;
  if (detail.isPending) return <Empty title="Cargando código…" />;
  if (!detail.data?.item) return null;
  return (
    <>
      <ClassificationChoices
        model={model}
        choices={choices}
        panel={props.panel}
        busy={save.isPending}
      />
      {choices.error && (
        <div className="cw-toolbar" role="alert">
          No se pudieron cargar los sistemas del componente.
          <button type="button" className="text-button" onClick={() => void choices.refetch()}>
            Reintentar sistemas
          </button>
        </div>
      )}
      <ClassificationSaveBar
        save={save}
        ready={canSaveClassification(choices, model)}
        close={props.onClose}
      />
    </>
  );
}

function ComponentEditor(props: ComponentEditorProps) {
  const reads = useCodeReads(props.code);
  const model = useClassificationDraft(props.code, reads);
  const save = useSaveClassification(props, reads, model);
  const { detail } = reads;
  return (
    <DetailFrame
      page={props.page ?? false}
      layer={1}
      title={classificationTitle(detail.data)}
      description={props.code}
      open
      onClose={props.onClose}
      wide
      busy={save.isPending}
    >
      <div className="component-workspace">
        {detail.error && <ErrorBox error={detail.error} retry={() => void detail.refetch()} />}
        <CodeEditorContent model={model} reads={reads} props={props} save={save} />
      </div>
    </DetailFrame>
  );
}

type HistoryProps = {
  history?: ComponentHistory[];
  error: Error | null;
  pending: boolean;
  retry: () => void;
  onSaved: (message: string) => void;
  hasMore: boolean;
  loadingMore: boolean;
  loadMore: () => void;
};
type HistoryValues = NonNullable<ComponentHistory['new_values']>;

function useUndoComponentChange(onSaved: HistoryProps['onSaved']) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ entry, reason }: { entry: ComponentHistory; reason: string }) => {
      const version = Number(entry.new_values?.version || 0);
      if (!version)
        throw new ApiError('Esta entrada no contiene una versión que pueda deshacerse.');
      return api<{ ok: boolean }>(
        `/componentes/correcciones/${entry.entity_kind}/${entry.entity_id}/deshacer`,
        {
          method: 'POST',
          body: JSON.stringify({ expected_version: version, reason, recalculate: true }),
        },
      );
    },
    onSuccess: () => {
      onSaved('Corrección deshecha.');
      void client.invalidateQueries({ queryKey: ['components-history'] });
    },
  });
}

function withLatestEntry(history: ComponentHistory[]) {
  const seen = new Set<string>();
  return history.map((entry) => {
    const key = JSON.stringify([entry.entity_kind, entry.entity_id]);
    const latest = !seen.has(key);
    seen.add(key);
    return { entry, latest };
  });
}

const historyEntityTitles = new Map([
  ['minimum_quantity', 'Cantidad mínima de cambio'],
  ['component_workspace', 'Configuración del componente'],
  ['variant_keywords', 'Palabras clave de variante'],
  ['vehicle_technical', 'Datos técnicos del vehículo'],
  ['compatibility', 'Compatibilidad de componente'],
  ['technical_catalog', 'Catálogo técnico'],
  ['classification', 'Clasificación de componente'],
  ['frequency', 'Frecuencia vigente'],
  ['output_quota', 'Cupo por kilometraje'],
  ['component_plan', 'Plan preventivo'],
]);

function historyEntryTitle(kind: ComponentHistory['entity_kind'], values: HistoryValues) {
  if (kind === 'code_state') return values.active ? 'Código reactivado' : 'Código inactivo';
  return historyEntityTitles.get(kind) || 'Control independiente';
}

function HistoryEntryIdentity({
  kind,
  values,
}: {
  kind: ComponentHistory['entity_kind'];
  values: HistoryValues;
}) {
  return (
    <>
      <strong>{historyEntryTitle(kind, values)}</strong>
      <span>
        {String(values.padron || values.code || values.component || values.label || '')}
        {values.family ? ` · ${String(values.family)}` : ''}
        {values.maintenance_type ? ` · ${String(values.maintenance_type)}` : ''}
      </span>
      <small>{String(values.reason || '')}</small>
    </>
  );
}

function historyPlanAction(action: string) {
  if (action === 'activity_added') return 'Actividad asociada';
  return action === 'excluded' ? 'Componente quitado' : 'Componente incluido';
}

function genericHistoryValue(entry: ComponentHistory, values: HistoryValues) {
  if (entry.entity_kind === 'component_plan') return historyPlanAction(entry.action);
  return String(values.attribute || values.code || values.component || 'Configuración');
}

function HistoryAuditValues({ entry, values }: { entry: ComponentHistory; values: HistoryValues }) {
  return (
    <>
      <strong>{genericHistoryValue(entry, values)}</strong>
      <span>Versión {String(values.version || '1')}</span>
      <details>
        <summary>Ver valores anteriores y nuevos</summary>
        <pre className="technical-audit-values">
          {JSON.stringify({ anterior: entry.previous_values, nuevo: entry.new_values }, null, 2)}
        </pre>
      </details>
    </>
  );
}

function HistoryQuotaValue({ values }: { values: HistoryValues }) {
  const label =
    values.policy_type === 'liquid'
      ? `Mediana familiar + ${number(Number(values.tolerance_percent || 0))} %`
      : `${number(Number(values.quota_quantity))} ${String(values.unit || '')}`;
  return (
    <>
      <strong>{label}</strong>
      <span>
        {kilometers(Number(values.window_km))} km · {String(values.family || '')}
      </span>
    </>
  );
}

function HistoryClassifiedValue({ values }: { values: HistoryValues }) {
  return (
    <>
      <strong>{String(values.component || '—')}</strong>
      <span>{String(values.system || '—')}</span>
    </>
  );
}

function HistoryValue({ entry, values }: { entry: ComponentHistory; values: HistoryValues }) {
  switch (entry.entity_kind) {
    case 'code_state':
      return <strong>{values.active ? 'Activo' : 'Inactivo'}</strong>;
    case 'classification':
      return <HistoryClassifiedValue values={values} />;
    case 'frequency':
      return (
        <>
          <strong>{kilometers(Number(values.frequency_km))} km</strong>
          <span>{String(values.family || '')}</span>
        </>
      );
    case 'output_quota':
      return <HistoryQuotaValue values={values} />;
    case 'independent_policy':
      return (
        <>
          <strong>{kilometers(Number(values.default_frequency_km))} km</strong>
          <span>Frecuencia base</span>
        </>
      );
    default:
      return <HistoryAuditValues entry={entry} values={values} />;
  }
}

function canUndoEntry(entry: ComponentHistory, latest: boolean) {
  if (!latest || entry.new_values?.active !== true) return false;
  if (entry.entity_kind !== 'classification' && entry.entity_kind !== 'frequency') return false;
  return entry.action !== 'frequency_seeded' && !entry.action.endsWith('reverted');
}

function ComponentUndoButton({
  entry,
  latest,
  undo,
}: {
  entry: ComponentHistory;
  latest: boolean;
  undo: ReturnType<typeof useUndoComponentChange>;
}) {
  if (!canUndoEntry(entry, latest)) return null;
  function revert() {
    const reason = window.prompt('Motivo para deshacer esta corrección:')?.trim();
    if (reason) undo.mutate({ entry, reason });
  }
  return (
    <button className="button secondary" disabled={undo.isPending} onClick={revert}>
      <RotateCcw size={15} /> Deshacer
    </button>
  );
}

function ComponentHistoryRow({
  entry,
  latest,
  undo,
}: {
  entry: ComponentHistory;
  latest: boolean;
  undo: ReturnType<typeof useUndoComponentChange>;
}) {
  const values = entry.new_values || entry.previous_values || {};
  return (
    <article className="component-history-row">
      <div className="history-time">
        <Clock3 />
        <span>{date(entry.occurred_at, true)}</span>
        <small>{entry.actor}</small>
      </div>
      <div className="history-change">
        <History />
        <div>
          <HistoryEntryIdentity kind={entry.entity_kind} values={values} />
        </div>
      </div>
      <div className="history-value">
        <HistoryValue entry={entry} values={values} />
      </div>
      <ComponentUndoButton entry={entry} latest={latest} undo={undo} />
    </article>
  );
}

function HistoryLoadState({
  error,
  pending,
  hasEntries,
  retry,
}: Pick<HistoryProps, 'error' | 'pending' | 'retry'> & { hasEntries: boolean }) {
  if (error && !hasEntries)
    return (
      <div className="component-section">
        <ErrorBox error={error} retry={retry} />
      </div>
    );
  if (pending)
    return (
      <div className="component-section">
        <Empty title="Cargando historial…" />
      </div>
    );
  return null;
}

function ComponentHistoryPager({
  count,
  hasMore,
  loadingMore,
  loadMore,
}: Pick<HistoryProps, 'hasMore' | 'loadingMore' | 'loadMore'> & { count: number }) {
  if (!count) return null;
  return (
    <div className="pagination component-pagination">
      <span aria-live="polite">Mostrando {number(count)} cambios</span>
      {hasMore && (
        <button className="button secondary" disabled={loadingMore} onClick={loadMore}>
          {loadingMore ? 'Cargando cambios…' : 'Mostrar más cambios'}
        </button>
      )}
    </div>
  );
}

function ComponentHistoryView(props: HistoryProps) {
  const { history, error, pending, retry, onSaved, loadMore } = props;
  const undo = useUndoComponentChange(onSaved);
  const entries = useMemo(() => withLatestEntry(history ?? []), [history]);
  if (pending || (error && !entries.length)) {
    return (
      <HistoryLoadState
        error={error}
        pending={pending}
        hasEntries={Boolean(entries.length)}
        retry={retry}
      />
    );
  }
  return (
    <div className="component-section component-history">
      <div className="component-section-heading">
        <div>
          <h2>Historial de cambios</h2>
          <p>Consulta qué se cambió, por qué y cuándo se solicitó recalcular.</p>
        </div>
      </div>
      {entries.length ? (
        entries.map(({ entry, latest }) => (
          <ComponentHistoryRow key={entry.id} entry={entry} latest={latest} undo={undo} />
        ))
      ) : (
        <Empty title="Todavía no hay correcciones" />
      )}
      <ComponentHistoryPager {...props} count={entries.length} />
      {error && <ErrorBox error={error} retry={loadMore} />}
      {undo.error && <ErrorBox error={undo.error} />}
    </div>
  );
}
