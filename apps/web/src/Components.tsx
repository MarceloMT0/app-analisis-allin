import { kilometers } from './distanceFormat';
import './styles/component-workspace.css';
import { currentFrequency } from './CurrentCodeConfiguration';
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
import { useEffect, useState } from 'react';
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

export function Components({ onSaved }: { onSaved: (message: string) => void }) {
  const client = useQueryClient();
  const route = resolveRoute(useLocation());
  const view: View =
    route.view?.[0] === 'pendientes'
      ? 'pending'
      : route.view?.[0] === 'historial'
        ? 'history'
        : 'components';
  const mode: ComponentMode = route.view?.[0] === 'codigos' ? 'catalog' : 'controlled';
  const [query, setQuery] = useViewState('query', '');
  const [debouncedQuery, setDebouncedQuery] = useState(query);
  const [component, setComponent] = useViewState<string[]>('component', []);
  const [system, setSystem] = useViewState<string[]>('system', []);
  const [status, setStatus] = useViewState<string[]>('status', []);
  const [activity, setActivity] = useViewState('activity', 'active');
  const [sort, setSort] = useViewState(
    'sort',
    view === 'pending' ? 'status' : mode === 'catalog' ? 'code_asc' : 'component_asc',
  );
  const [offset, setOffset] = useViewState('offset', 0);
  const [legacyCode, setLegacyCode] = useViewState<string | null>('edit_code', null);
  const [legacyComponent, setLegacyComponent] = useViewState<string | null>('edit_component', null);
  const catalog = route.area?.id === 'catalogo';
  const entityPage = route.catalogDetail || route.codeDetail;
  const selectedCode = route.codeDetail ? route.params.get('edit_code') : legacyCode;
  const selectedComponent = route.catalogDetail
    ? route.params.get('edit_component')
    : legacyComponent;
  useEffect(() => {
    const keys = [
      'family',
      ...(selectedCode ? ['codeTab'] : []),
      'frequencyFamily',
      ...(route.unclassified ? ['status'] : []),
      ...(view === 'pending' &&
      !route.unclassified &&
      status.some((value) => !['pending', 'conflict', 'corrected'].includes(value))
        ? ['status', 'offset']
        : []),
    ].filter((key) => route.actualParams.has(key));
    if (keys.length) clearViewState(keys);
  }, [route.base, route.actualParams.toString(), selectedCode, route.unclassified, view]);

  function queryReturn() {
    return observationReturn(route.actualParams.get('reviewReturn')) ?? catalogQueryLocation(route);
  }
  function setSelectedCode(value: string | null) {
    if (route.codeDetail && value === null) {
      backToQuery(queryReturn());
      return;
    }
    if (catalog && !route.catalogDetail && value) {
      const params = new URLSearchParams(window.location.search);
      params.delete('edit_code');
      document
        .getElementById(`catalog-code-${encodeURIComponent(value)}`)
        ?.focus({ preventScroll: true });
      navigate(`/app/catalogo/codigos/${encodeURIComponent(value)}?${params}`, false);
    } else setLegacyCode(value);
  }
  function setSelectedComponent(value: string | null, system?: string) {
    if (!catalog) {
      setLegacyComponent(value);
      return;
    }
    if (value === null) {
      backToQuery(queryReturn());
      return;
    }
    const params = new URLSearchParams(window.location.search);
    params.delete('edit_component');
    params.delete('edit_code');
    params.set('entity_component', value);
    if (system) params.set('entity_system', system);
    else params.delete('entity_system');
    if (!route.catalogDetail)
      document
        .getElementById(`catalog-component-${encodeURIComponent(value)}`)
        ?.focus({ preventScroll: true });
    navigate(
      `/app/catalogo/componentes/detalle?${params}`,
      false,
      route.catalogDetail,
      route.catalogDetail,
    );
  }
  useEffect(() => {
    const timeout = window.setTimeout(() => setDebouncedQuery(query), 300);
    return () => window.clearTimeout(timeout);
  }, [query]);

  const params = queryParams({
    sort,
    offset: String(offset),
    limit: view === 'pending' ? '30' : '50',
  });
  if (debouncedQuery) params.set('query', debouncedQuery);
  params.set('activity', activity);
  component.forEach((value) => params.append('component', value));
  system.forEach((value) => params.append('system', value));
  const pendingStatuses = ['pending', 'conflict', 'corrected'];
  if (view === 'pending' && !route.unclassified) params.set('observations_only', 'true');
  const selectedPendingStatuses = status.filter((value) => pendingStatuses.includes(value));
  const requestedStatuses = route.unclassified
    ? ['unclassified']
    : view === 'pending'
      ? selectedPendingStatuses.length
        ? selectedPendingStatuses
        : []
      : status;
  requestedStatuses.forEach((value) => params.append('status', value));
  const panel = useQuery({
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
      route.unclassified,
    ],
    queryFn: ({ signal }) => api<ComponentPanel>(`/componentes?${params}`, { signal }),
    placeholderData: keepPreviousData,
    staleTime: 30_000,
    enabled: !entityPage && (view === 'pending' || (view === 'components' && mode === 'catalog')),
  });
  const controlledParams = queryParams({
    sort: sort.startsWith('component') || sort === 'codes_desc' ? sort : 'component_asc',
    offset: String(offset),
    limit: '50',
  });
  if (debouncedQuery) controlledParams.set('query', debouncedQuery);
  system.forEach((value) => controlledParams.append('system', value));
  const controlledPanel = useQuery({
    queryKey: ['controlled-components', debouncedQuery, system, sort, offset],
    queryFn: ({ signal }) =>
      api<ControlledComponentPanel>(`/componentes/agrupados?${controlledParams}`, { signal }),
    placeholderData: keepPreviousData,
    staleTime: 30_000,
    enabled: !entityPage && view === 'components' && mode === 'controlled',
  });
  const history = useComponentHistory(view === 'history');

  function clearFilters() {
    setQuery('');
    setActivity('active');
    setComponent([]);
    setSystem([]);
    setStatus([]);
    setSort(view === 'pending' ? 'status' : mode === 'controlled' ? 'component_asc' : 'code_asc');
    setOffset(0);
  }

  const visibleItems = route.unclassified
    ? panel.data?.items.filter((item) => item.status === 'unclassified')
    : panel.data?.items;
  const controlledSearching = query !== debouncedQuery || controlledPanel.isFetching;
  const catalogSearching = query !== debouncedQuery || panel.isFetching;
  const activeSearching = mode === 'controlled' ? controlledSearching : catalogSearching;

  return (
    <section className="components-view" aria-label="Gestión de componentes">
      {view === 'components' && !entityPage && (
        <div className="component-section">
          {mode === 'controlled' ? (
            <>
              <ControlledComponentFilters
                data={controlledPanel.data}
                query={query}
                setQuery={setQuery}
                system={system}
                setSystem={setSystem}
                sort={sort}
                setSort={setSort}
                clear={clearFilters}
                resetOffset={() => setOffset(0)}
                searching={controlledSearching}
              />
              <ComponentSearchRegion searching={controlledSearching}>
                <ControlledComponentResults panel={controlledPanel} open={setSelectedComponent} />
              </ComponentSearchRegion>
            </>
          ) : (
            <>
              <ComponentFilters
                data={panel.data}
                query={query}
                setQuery={setQuery}
                component={component}
                setComponent={setComponent}
                system={system}
                setSystem={setSystem}
                status={status}
                setStatus={setStatus}
                sort={sort}
                setSort={setSort}
                clear={clearFilters}
                resetOffset={() => setOffset(0)}
                searching={catalogSearching}
              />
              <ComponentSearchRegion searching={catalogSearching}>
                <label className="cw-inactive-filter">
                  <input
                    type="checkbox"
                    checked={activity === 'all'}
                    onChange={(e) => {
                      setActivity(e.target.checked ? 'all' : 'active');
                      setOffset(0);
                    }}
                  />
                  Ver inactivos
                </label>
                <ComponentResults
                  panel={panel}
                  items={visibleItems}
                  open={setSelectedCode}
                  emptyTitle="No encontramos componentes"
                />
              </ComponentSearchRegion>
            </>
          )}
          {(mode === 'controlled' ? controlledPanel.data : panel.data) && (
            <ComponentPagination
              offset={offset}
              limit={50}
              total={mode === 'controlled' ? controlledPanel.data!.total : panel.data!.total}
              searching={activeSearching}
              setOffset={setOffset}
            />
          )}
        </div>
      )}

      {view === 'pending' && !entityPage && (
        <div className="component-section">
          <div className="component-section-heading">
            <div>
              <h2>{route.unclassified ? 'Códigos por clasificar' : 'Con observaciones'}</h2>
              <p>
                {route.unclassified
                  ? 'Códigos sin componente controlado asignado.'
                  : 'Códigos clasificados con advertencias. Abre una observación para revisar su origen o corregirla.'}
              </p>
            </div>
          </div>
          {panel.data && (
            <SummaryStrip
              label="Resumen de componentes"
              items={[
                {
                  label: route.unclassified ? 'sin clasificar' : 'con observaciones',
                  icon: route.unclassified ? Tag : AlertTriangle,
                  value: number(
                    route.unclassified
                      ? panel.data.unclassified_total
                      : (panel.data.observation_total ?? panel.data.review_total),
                  ),
                  tone: 'attention',
                },
                { label: 'en esta consulta', icon: Search, value: number(panel.data.total) },
              ]}
            />
          )}
          <ComponentFilters
            data={panel.data}
            query={query}
            setQuery={setQuery}
            component={component}
            setComponent={setComponent}
            system={system}
            setSystem={setSystem}
            status={status}
            setStatus={setStatus}
            sort={sort}
            setSort={setSort}
            clear={clearFilters}
            resetOffset={() => setOffset(0)}
            pendingOnly
            unclassifiedOnly={route.unclassified}
            searching={catalogSearching}
          />
          <ComponentSearchRegion searching={catalogSearching} label="Cargando pendientes…">
            <ComponentResults
              panel={panel}
              items={visibleItems}
              open={setSelectedCode}
              onObservation={
                route.unclassified
                  ? undefined
                  : (item, observation) => {
                      navigate(
                        observationLocation(
                          item,
                          observation,
                          window.location.pathname + window.location.search,
                        ),
                        false,
                      );
                    }
              }
              emptyTitle={
                route.unclassified
                  ? 'No hay códigos por clasificar con estos filtros'
                  : 'No hay observaciones con estos filtros'
              }
            />
          </ComponentSearchRegion>
          {panel.data && (
            <ComponentPagination
              offset={offset}
              limit={30}
              total={panel.data.total}
              searching={catalogSearching}
              setOffset={setOffset}
            />
          )}
        </div>
      )}

      {view === 'history' && (
        <ComponentHistoryView
          history={history.entries}
          error={history.error}
          pending={history.isPending}
          hasMore={history.hasNextPage}
          loadingMore={history.isFetchingNextPage}
          loadMore={() => void history.fetchNextPage()}
          retry={() => void history.refetch()}
          onSaved={(value) => {
            onSaved(value);
            void client.invalidateQueries({ queryKey: ['components'] });
          }}
        />
      )}

      {selectedCode && (
        <ComponentEditor
          page={route.codeDetail}
          code={selectedCode}
          panel={panel.data}
          onClose={() => setSelectedCode(null)}
          onSaved={(value) => {
            onSaved(value);
            void client.invalidateQueries({ queryKey: ['components'] });
            void client.invalidateQueries({ queryKey: ['components-history'] });
            void client.invalidateQueries({ queryKey: ['component-detail', selectedCode] });
            void client.invalidateQueries({ queryKey: ['controlled-component-detail'] });
            void client.invalidateQueries({ queryKey: ['controlled-components'] });
            void client.invalidateQueries({ queryKey: ['compatibility'] });
          }}
        />
      )}
      {selectedComponent && (
        <ComponentWorkspace
          key={selectedComponent}
          page={route.catalogDetail}
          expectedSystem={route.actualParams.get('entity_system')}
          component={selectedComponent}
          onRenamed={setSelectedComponent}
          onCode={setSelectedCode}
          panel={controlledPanel.data}
          onClose={() => setSelectedComponent(null)}
          onSaved={(value) => {
            onSaved(value);
            void client.invalidateQueries({ queryKey: ['components'] });
            void client.invalidateQueries({ queryKey: ['controlled-components'] });
            void client.invalidateQueries({ queryKey: ['component-family-plans'] });
            void client.invalidateQueries({ queryKey: ['components-history'] });
          }}
        />
      )}
    </section>
  );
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
  function update(setter: (value: string) => void, value: string) {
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
        options={(data?.components ?? []).map((value) => ({ value: value, label: value }))}
        selected={component}
        onChange={(values) => {
          setComponent(values);
          resetOffset();
        }}
      />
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
      {!unclassifiedOnly && (
        <MultiSelectFilter
          label="Estado"
          emptyLabel="Todos"
          options={(data?.statuses ?? []).filter(
            (option) => !pendingOnly || ['pending', 'conflict', 'corrected'].includes(option.value),
          )}
          selected={status}
          onChange={(values) => {
            setStatus(values);
            resetOffset();
          }}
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
            <tr
              key={group.component}
              className="clickable-row"
              onClick={() =>
                open(
                  group.component,
                  group.system || (group.systems.length === 1 ? group.systems[0] : undefined),
                )
              }
            >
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
                {group.families.length ? (
                  <>
                    <strong>{group.families.slice(0, 2).join(' · ')}</strong>
                    {group.families.length > 2 && (
                      <small>+{group.families.length - 2} familias</small>
                    )}
                  </>
                ) : (
                  'Sin uso en plan'
                )}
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
          ))}
        </tbody>
      </table>
    </div>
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
            <tr
              key={item.code}
              className="clickable-row"
              onClick={() => {
                const first = item.observations?.[0];
                if (onObservation && first) onObservation(item, first);
                else open(item.code);
              }}
            >
              <td>
                <button
                  id={`catalog-code-${encodeURIComponent(item.code)}`}
                  className="component-code component-description-title"
                  type="button"
                >
                  {item.erp_description || item.erp_name || 'Sin descripción'}
                </button>
                <small className="component-erp-code">{item.code}</small>
                {item.erp_description && (
                  <small className="component-erp-evidence">
                    {number(item.erp_movement_count)} movimientos
                    {item.erp_last_movement_date
                      ? ` · última salida ${date(item.erp_last_movement_date)}`
                      : ''}
                    {item.erp_description_variants > 1
                      ? ` · ${number(item.erp_description_variants)} descripciones`
                      : ''}
                  </small>
                )}
                {onObservation && item.observations?.length ? (
                  <ul
                    className="catalog-observation-links"
                    aria-label={`Observaciones de ${item.code}`}
                  >
                    {item.observations.map((observation, index) => (
                      <li key={`${observation.kind}-${index}`}>
                        <a
                          id={`catalog-issue-${encodeURIComponent(item.code)}-${index}`}
                          href={observationLocation(
                            item,
                            observation,
                            window.location.pathname + window.location.search,
                          )}
                          onClick={(event) => {
                            event.stopPropagation();
                            if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey)
                              return;
                            event.preventDefault();
                            onObservation(item, observation);
                          }}
                        >
                          {observation.message}
                          {observation.family ? ` · ${observation.family}` : ''} —{' '}
                          {observationAction(observation)}
                        </a>
                      </li>
                    ))}
                  </ul>
                ) : (
                  item.issues[0] && <em>{item.issues[0]}</em>
                )}
              </td>
              <td>{item.effective_component || 'Sin clasificar'}</td>
              <td>{item.effective_system || '—'}</td>
              <td>
                {item.families.length ? `${item.families.length} familias` : 'Sin uso en plan'}
              </td>
              <td>{currentFrequency(item)}</td>
              <td>
                {item.is_active === false ? (
                  <span className="cw-use-badge">Inactivo</span>
                ) : (
                  <StatusPill status={item.status} />
                )}
              </td>
              <td>
                <button
                  className="icon-button"
                  type="button"
                  aria-label={`Revisar código ${item.code}`}
                >
                  <ChevronRight size={18} />
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ComponentEditor({
  code,
  panel,
  onClose,
  onSaved,
  page = false,
}: {
  code: string;
  panel?: ComponentPanel;
  onClose: () => void;
  onSaved: (message: string) => void;
  page?: boolean;
}) {
  const client = useQueryClient();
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
  const [component, setComponent] = useState('');
  const [system, setSystem] = useState('');
  const [error, setError] = useState<Error | null>(null);
  const componentSystems = choices.data?.component_systems?.[component] ?? [];
  const resolvedSystem =
    componentSystems.length === 1
      ? componentSystems[0]
      : componentSystems.length && !componentSystems.includes(system)
        ? ''
        : system;

  const variantScope = JSON.stringify([code, component, resolvedSystem]);
  const [variantChoice, setVariantChoice] = useState<{ scope: string; id: string } | null>(null);
  const variantOptions = useQuery({
    queryKey: ['code-classification-variants', code, component, resolvedSystem],
    queryFn: ({ signal }) =>
      api<CodeVariantOptions>(
        `/componentes/${encodeURIComponent(code)}/clasificacion-variantes?${new URLSearchParams({ component, system: resolvedSystem })}`,
        { signal },
      ),
    enabled: Boolean(
      detail.data &&
      choices.data &&
      component.trim() &&
      (!componentSystems.length || resolvedSystem),
    ),
  });
  const variantId =
    variantChoice?.scope === variantScope
      ? variantChoice.id
      : (variantOptions.data?.current_variant_id ?? '');
  const variantChanged =
    variantChoice?.scope === variantScope &&
    variantId !== (variantOptions.data?.current_variant_id ?? '');
  const selectedVariant = variantOptions.data?.variants.find((value) => value.id === variantId);

  useEffect(() => {
    if (!detail.data) return;
    const item = detail.data.item;
    setVariantChoice(null);
    setComponent(item.effective_component || '');
    setSystem(item.effective_system || '');
  }, [
    code,
    detail.data?.classification_id,
    detail.data?.item.classification_version,
    detail.data?.item.effective_component,
    detail.data?.item.effective_system,
  ]);

  const clearDraft = useDraft(
    Boolean(
      detail.data &&
      (component !== (detail.data.item.effective_component || '') ||
        resolvedSystem !== (detail.data.item.effective_system || '') ||
        variantChanged),
    ),
    page,
  );
  const save = useMutation({
    mutationFn: () => {
      setError(null);
      return api<ComponentDetail>(`/componentes/${encodeURIComponent(code)}/correccion`, {
        method: 'POST',
        body: JSON.stringify({
          component,
          system: resolvedSystem,
          // Classification saves must preserve links hidden from this editor.
          equivalent_codes: detail.data?.item.equivalent_codes ?? [],
          expected_version: detail.data?.item.classification_version,
          ...(variantChanged
            ? {
                variant_assignment: {
                  variant_id: selectedVariant?.id ?? null,
                  variant_expected_version: selectedVariant?.version ?? null,
                  expected_version: variantOptions.data?.policy_version ?? null,
                },
              }
            : {}),
          recalculate: true,
        }),
      });
    },
    onSuccess: (value) => {
      clearDraft();
      client.setQueryData(['component-detail', code], value);
      onSaved('Corrección guardada.');
      onClose();
    },
    onError: (value) => setError(value as Error),
  });

  const item = detail.data?.item;
  const erpDescriptions = detail.data?.erp_descriptions ?? [];
  const canSave = Boolean(
    choices.data &&
    variantOptions.data &&
    component.trim() &&
    (!componentSystems.length || resolvedSystem.trim()) &&
    (!variantId || selectedVariant),
  );
  return (
    <DetailFrame
      page={page}
      layer={1}
      title={
        item?.erp_description || erpDescriptions[0]?.description || item?.erp_name || 'Código ERP'
      }
      description={code}
      open
      onClose={onClose}
      wide
      busy={save.isPending}
    >
      <div className="component-workspace">
        {detail.error && <ErrorBox error={detail.error} retry={() => void detail.refetch()} />}
        {detail.isPending ? (
          <Empty title="Cargando código…" />
        ) : (
          item && (
            <>
              <section aria-label="Clasificación del código">
                <div className="cw-fields code-classification-fields">
                  <ComponentPicker
                    value={component}
                    options={choices.data?.components ?? panel?.components ?? []}
                    loading={choices.isPending}
                    error={choices.error}
                    disabled={save.isPending}
                    onChange={(value) => {
                      setVariantChoice(null);
                      setComponent(value);
                      setSystem('');
                    }}
                    retry={() => void choices.refetch()}
                  />
                  <div className="code-system-field">
                    <label htmlFor="classification-system">Sistema</label>
                    {componentSystems.length > 1 ? (
                      <select
                        id="classification-system"
                        value={resolvedSystem}
                        disabled={save.isPending || choices.isPending}
                        aria-describedby="classification-system-help"
                        onChange={(event) => {
                          setVariantChoice(null);
                          setSystem(event.target.value);
                        }}
                      >
                        <option value="">Selecciona un sistema</option>
                        {componentSystems.map((value) => (
                          <option key={value} value={value}>
                            {value}
                          </option>
                        ))}
                      </select>
                    ) : (
                      <input
                        id="classification-system"
                        list="system-options"
                        value={resolvedSystem}
                        readOnly={componentSystems.length === 1}
                        disabled={save.isPending || choices.isPending}
                        placeholder={
                          choices.isPending ? 'Cargando sistemas…' : 'Sin sistema (opcional)'
                        }
                        aria-describedby="classification-system-help"
                        onChange={(event) => {
                          setVariantChoice(null);
                          setSystem(event.target.value.toUpperCase());
                        }}
                      />
                    )}
                    <datalist id="system-options">
                      {(choices.data?.systems ?? panel?.systems ?? []).map((value) => (
                        <option key={value} value={value} />
                      ))}
                    </datalist>
                    <span id="classification-system-help" className="cw-caption" role="status">
                      {choices.isPending
                        ? 'Consultando los sistemas del componente…'
                        : choices.error && !choices.data
                          ? 'No se pudieron consultar los sistemas. Reintenta la carga.'
                          : componentSystems.length === 1
                            ? 'Sistema del componente, completado automáticamente.'
                            : componentSystems.length > 1
                              ? 'El componente tiene varios sistemas. Elige uno para guardar.'
                              : 'Este componente no tiene sistema. Puedes guardar el campo vacío.'}
                    </span>
                  </div>
                  {Boolean(
                    variantOptions.data?.variants.length ||
                    (variantChoice?.scope === variantScope && variantChoice.id),
                  ) && (
                    <div className="code-system-field">
                      <label htmlFor="classification-variant">Variante</label>
                      <select
                        id="classification-variant"
                        value={variantId}
                        disabled={save.isPending || variantOptions.isFetching}
                        aria-describedby="classification-variant-help"
                        onChange={(event) =>
                          setVariantChoice({ scope: variantScope, id: event.target.value })
                        }
                      >
                        <option value="">Sin variante</option>
                        {variantOptions.data?.variants.map((value) => (
                          <option key={value.id} value={value.id}>
                            {value.name}
                          </option>
                        ))}
                      </select>
                      <span id="classification-variant-help" className="cw-caption">
                        Opcional. Se guardará junto con la clasificación del código.
                      </span>
                    </div>
                  )}
                </div>
                {variantOptions.isFetching && (
                  <p className="cw-caption" role="status">
                    Consultando variantes del componente…
                  </p>
                )}
                {variantOptions.error && (
                  <ErrorBox
                    error={variantOptions.error}
                    retry={() => void variantOptions.refetch()}
                  />
                )}
              </section>
              {choices.error && (
                <div className="cw-toolbar" role="alert">
                  No se pudieron cargar los sistemas del componente.
                  <button
                    type="button"
                    className="text-button"
                    onClick={() => void choices.refetch()}
                  >
                    Reintentar sistemas
                  </button>
                </div>
              )}
              {error && <ErrorBox error={error} />}
              <div className="cw-save-bar">
                <button className="button secondary" disabled={save.isPending} onClick={onClose}>
                  Cancelar
                </button>
                <button
                  className="button primary"
                  disabled={!canSave || save.isPending}
                  onClick={() => save.mutate()}
                >
                  {save.isPending ? 'Guardando…' : 'Guardar'}
                </button>
              </div>
            </>
          )
        )}
      </div>
    </DetailFrame>
  );
}

function ComponentHistoryView({
  history,
  error,
  pending,
  retry,
  onSaved,
  hasMore,
  loadingMore,
  loadMore,
}: {
  history?: ComponentHistory[];
  error: Error | null;
  pending: boolean;
  retry: () => void;
  onSaved: (message: string) => void;
  hasMore: boolean;
  loadingMore: boolean;
  loadMore: () => void;
}) {
  const client = useQueryClient();
  const undo = useMutation({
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
  const latestEntries = new Map<string, string>();
  for (const entry of history ?? []) {
    const key = JSON.stringify([entry.entity_kind, entry.entity_id]);
    if (!latestEntries.has(key)) latestEntries.set(key, entry.id);
  }
  if (error && !history?.length)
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
  return (
    <div className="component-section component-history">
      <div className="component-section-heading">
        <div>
          <h2>Historial de cambios</h2>
          <p>Consulta qué se cambió, por qué y cuándo se solicitó recalcular.</p>
        </div>
      </div>
      {!history?.length ? (
        <Empty title="Todavía no hay correcciones" />
      ) : (
        history.map((entry) => {
          const values = entry.new_values || entry.previous_values || {};
          const active = entry.new_values?.active === true;
          const latestForEntity =
            latestEntries.get(JSON.stringify([entry.entity_kind, entry.entity_id])) === entry.id;
          const title =
            entry.entity_kind === 'minimum_quantity'
              ? 'Cantidad mínima de cambio'
              : entry.entity_kind === 'component_workspace'
                ? 'Configuración del componente'
                : entry.entity_kind === 'variant_keywords'
                  ? 'Palabras clave de variante'
                  : entry.entity_kind === 'code_state'
                    ? values.active
                      ? 'Código reactivado'
                      : 'Código inactivo'
                    : entry.entity_kind === 'vehicle_technical'
                      ? 'Datos técnicos del vehículo'
                      : entry.entity_kind === 'compatibility'
                        ? 'Compatibilidad de componente'
                        : entry.entity_kind === 'technical_catalog'
                          ? 'Catálogo técnico'
                          : entry.entity_kind === 'classification'
                            ? 'Clasificación de componente'
                            : entry.entity_kind === 'frequency'
                              ? 'Frecuencia vigente'
                              : entry.entity_kind === 'output_quota'
                                ? 'Cupo por kilometraje'
                                : 'Control independiente';
          return (
            <article className="component-history-row" key={entry.id}>
              <div className="history-time">
                <Clock3 />
                <span>{date(entry.occurred_at, true)}</span>
                <small>{entry.actor}</small>
              </div>
              <div className="history-change">
                <History />
                <div>
                  <strong>
                    {entry.entity_kind === 'component_plan' ? 'Plan preventivo' : title}
                  </strong>
                  <span>
                    {String(values.padron || values.code || values.component || values.label || '')}
                    {values.family ? ` · ${String(values.family)}` : ''}
                    {values.maintenance_type ? ` · ${String(values.maintenance_type)}` : ''}
                  </span>
                  <small>{String(values.reason || '')}</small>
                </div>
              </div>
              <div className="history-value">
                {entry.entity_kind === 'code_state' ? (
                  <strong>{values.active ? 'Activo' : 'Inactivo'}</strong>
                ) : entry.entity_kind === 'classification' ? (
                  <>
                    <strong>{String(values.component || '—')}</strong>
                    <span>{String(values.system || '—')}</span>
                  </>
                ) : entry.entity_kind === 'frequency' ? (
                  <>
                    <strong>{kilometers(Number(values.frequency_km))} km</strong>
                    <span>{String(values.family || '')}</span>
                  </>
                ) : entry.entity_kind === 'output_quota' ? (
                  <>
                    <strong>
                      {values.policy_type === 'liquid'
                        ? `Mediana familiar + ${number(Number(values.tolerance_percent || 0))} %`
                        : `${number(Number(values.quota_quantity))} ${String(values.unit || '')}`}
                    </strong>
                    <span>
                      {kilometers(Number(values.window_km))} km · {String(values.family || '')}
                    </span>
                  </>
                ) : entry.entity_kind === 'independent_policy' ? (
                  <>
                    <strong>{kilometers(Number(values.default_frequency_km))} km</strong>
                    <span>Frecuencia base</span>
                  </>
                ) : (
                  <>
                    <strong>
                      {String(
                        entry.entity_kind === 'component_plan'
                          ? entry.action === 'activity_added'
                            ? 'Actividad asociada'
                            : entry.action === 'excluded'
                              ? 'Componente quitado'
                              : 'Componente incluido'
                          : values.attribute || values.code || values.component || 'Configuración',
                      )}
                    </strong>
                    <span>Versión {String(values.version || '1')}</span>
                    <details>
                      <summary>Ver valores anteriores y nuevos</summary>
                      <pre className="technical-audit-values">
                        {JSON.stringify(
                          { anterior: entry.previous_values, nuevo: entry.new_values },
                          null,
                          2,
                        )}
                      </pre>
                    </details>
                  </>
                )}
              </div>
              {(entry.entity_kind === 'classification' || entry.entity_kind === 'frequency') &&
                active &&
                latestForEntity &&
                entry.action !== 'frequency_seeded' &&
                !entry.action.endsWith('reverted') && (
                  <button
                    className="button secondary"
                    disabled={undo.isPending}
                    onClick={() => {
                      const reason = window.prompt('Motivo para deshacer esta corrección:');
                      if (reason?.trim()) undo.mutate({ entry, reason: reason.trim() });
                    }}
                  >
                    <RotateCcw size={15} /> Deshacer
                  </button>
                )}
            </article>
          );
        })
      )}
      {Boolean(history?.length) && (
        <div className="pagination component-pagination">
          <span aria-live="polite">Mostrando {number(history!.length)} cambios</span>
          {hasMore && (
            <button className="button secondary" disabled={loadingMore} onClick={loadMore}>
              {loadingMore ? 'Cargando cambios…' : 'Mostrar más cambios'}
            </button>
          )}
        </div>
      )}
      {error && Boolean(history?.length) && <ErrorBox error={error} retry={loadMore} />}
      {undo.error && <ErrorBox error={undo.error as Error} />}
    </div>
  );
}
