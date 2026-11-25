import { useEffect, useMemo, useRef, useState, type RefObject } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowUpRight, RefreshCw, X } from 'lucide-react';
import {
  appApi,
  number,
  type FichaComponentPanel,
  type FichaCriticalComparison,
  type FichaCriticalComponentItem,
  type FichaCriticalVehicle,
} from './api';
import { useLocation, useQueryDraft, useViewActive } from './navigation';
import { queryParams } from './queryFilters';
import { Empty, ErrorBox } from './ui';
import { MultiSelectFilter } from './MultiSelectFilter';
import { FilterToolbar } from './FilterToolbar';
import { ComponentSheetDetail } from './ComponentEvidence';
import { PartsLink } from './FleetPartsNavigation';
import { usePublicationState } from './publicationState';
import { FleetCriticalPicker } from './FleetCriticalPicker';
import { FleetCriticalRows } from './FleetCriticalRows';
import { FleetPager } from './FleetPager';
import {
  criticalComparisonScope,
  criticalDetailQuery,
  criticalPageSize as size,
  criticalSelectionLimit,
  criticalSelectionId as identity,
  type CriticalSelection as Selection,
  updateCriticalQuery,
} from './fleetCriticalQuery';
import './styles/fleet-critical.css';

const defaultStates = ['vencido'];
const stateChoices = [
  { value: 'vencido', label: 'Vencidos' },
  { value: 'proximo', label: 'Próximos' },
  { value: 'revisar', label: 'Por revisar' },
];
const criticalSorts = new Set(['priority', 'percent_desc', 'overdue_km_desc', 'padron_asc']);
const defaultSort = [{ value: 'priority', label: 'Más componentes vencidos' }];

function offsetOf(raw: string | null) {
  const value = Number(raw);
  return Number.isFinite(value) ? Math.max(0, Math.floor(value)) : 0;
}

function applySearch(value: string) {
  updateCriticalQuery({ query: value || null, criticalPickerOffset: null }, false);
}

function selectionFromQuery(raw: string): Selection | null {
  try {
    const value: { component?: unknown; system?: unknown } | null = JSON.parse(raw);
    if (typeof value?.component !== 'string' || typeof value.system !== 'string') return null;
    const { component, system } = value;
    if (!component.trim() || component.length > 200 || system.length > 200) return null;
    return { component, system };
  } catch {
    return null;
  }
}

function selections(values: string[]): Selection[] {
  const result = new Map<string, Selection>();
  for (const raw of values) {
    const item = selectionFromQuery(raw);
    if (item) result.set(identity(item), item);
  }
  return [...result.values()].slice(0, criticalSelectionLimit);
}

function includedStates(params: URLSearchParams) {
  const states = params
    .getAll('states')
    .filter((value) => stateChoices.some((choice) => choice.value === value));
  return states.length ? states : defaultStates;
}

function criticalSort(params: URLSearchParams) {
  const sort = params.get('sort');
  return sort && criticalSorts.has(sort) ? sort : 'priority';
}

function readCriticalLocation(location: string) {
  const params = new URL(location, window.location.origin).searchParams;
  return {
    calculation: params.get('criticalCalculation') || '',
    planned: params.get('criticalScope') === 'preventive_plan',
    selected: selections(params.getAll('critical')),
    query: params.get('query') || '',
    systems: params.getAll('system'),
    family: params.getAll('family'),
    operational: params.getAll('operationalStatus'),
    sort: criticalSort(params),
    states: includedStates(params),
    offset: offsetOf(params.get('offset')),
    pickerOffset: offsetOf(params.get('criticalPickerOffset')),
    expanded: params.getAll('criticalVehicle'),
    detailPadron: params.get('criticalPadron'),
    detailComponent: params.get('criticalComponent'),
    detailSystem: params.get('criticalSystem') || '',
    location,
  };
}

type Filters = ReturnType<typeof readCriticalLocation>;

function useInitialCalculation(
  calculation: string,
  catalog: ReturnType<typeof useCriticalCatalog>,
) {
  const published = catalog.data?.calculation_id;
  useEffect(() => {
    if (!calculation && published && !catalog.isPlaceholderData)
      updateCriticalQuery({ criticalCalculation: published }, false);
  }, [calculation, published, catalog.isPlaceholderData]);
}

function useCriticalCatalog(filters: Filters, pickerOpen: boolean) {
  const { calculation, planned, query, systems, pickerOffset } = filters;
  return useQuery({
    queryKey: ['fleet-critical', 'catalog', calculation, query, systems, pickerOffset],
    enabled: !calculation || (pickerOpen && !planned),
    staleTime: Infinity,
    queryFn: ({ signal }) =>
      appApi<FichaComponentPanel>(
        '/ficha/componentes?' +
          queryParams({
            query,
            system: systems,
            offset: String(pickerOffset),
            limit: String(size),
            calculation_id: calculation,
          }),
        { signal },
      ),
    placeholderData: (previous, prior) =>
      prior?.queryKey[2] === calculation ? previous : undefined,
  });
}

function useComparison(filters: Filters) {
  const { calculation, planned, selected, offset } = filters;
  const scope = criticalComparisonScope(filters);
  const query = useQuery({
    queryKey: ['fleet-critical', 'comparison', calculation, scope, offset],
    enabled: !!calculation && (planned || !!selected.length),
    staleTime: Infinity,
    queryFn: async ({ signal }) => {
      const request = new URLSearchParams(scope);
      request.set('offset', String(offset));
      request.set('limit', String(size));
      const data = await appApi<FichaCriticalComparison>(
        '/ficha/componentes/comparacion?' + request,
        { signal },
      );
      return { scope, data };
    },
    placeholderData: (previous, prior) =>
      prior?.queryKey[2] === calculation ? previous : undefined,
  });
  const data = query.data?.data;
  const results = query.data?.scope === scope ? data : undefined;
  return { query, data, results, busy: query.isFetching || query.isPlaceholderData };
}

type Comparison = ReturnType<typeof useComparison>;
type Catalog = ReturnType<typeof useCriticalCatalog>;

function useCriticalRefresh(calculation: string) {
  const active = useViewActive();
  const [refreshing, setRefreshing] = useState(false);
  const client = useQueryClient();
  const publication = usePublicationState();
  const latest = publication.data?.publications.preventive_status?.calculation_id;
  async function refresh() {
    setRefreshing(true);
    try {
      const status = await publication.refetch();
      const id = status.data?.publications.preventive_status?.calculation_id;
      if (!active.current) return;
      if (id && id !== calculation)
        updateCriticalQuery({ criticalCalculation: id, criticalPickerOffset: null });
      else await client.invalidateQueries({ queryKey: ['fleet-critical'] });
    } finally {
      setRefreshing(false);
    }
  }
  return { latest, refreshing, refresh };
}

function CriticalHeader({ calculation, busy }: { calculation: string; busy: boolean }) {
  const { latest, refreshing, refresh } = useCriticalRefresh(calculation);
  return (
    <>
      <header className="critical-heading">
        <h1>Comparar críticos</h1>
        <button
          className="button secondary"
          disabled={refreshing || busy}
          onClick={() => void refresh()}
        >
          <RefreshCw size={15} /> Actualizar datos
        </button>
      </header>
      {latest && calculation && latest !== calculation && (
        <div className="critical-new" role="status">
          <span>Hay nuevos resultados publicados.</span>
          <button className="text-button" disabled={refreshing} onClick={() => void refresh()}>
            Actualizar resultados
          </button>
        </div>
      )}
    </>
  );
}

function toggleSelection(selected: Selection[], item: Selection) {
  const id = identity(item);
  const exists = selected.some((value) => identity(value) === id);
  if (!exists && selected.length >= criticalSelectionLimit) return;
  const next = exists ? selected.filter((value) => identity(value) !== id) : [...selected, item];
  updateCriticalQuery({ critical: next.map((value) => JSON.stringify(value)) });
}

function SelectionChips({ selected, planned }: { selected: Selection[]; planned: boolean }) {
  if (planned || !selected.length) return null;
  return (
    <div className="critical-selected" aria-label="Componentes seleccionados">
      {selected.map((item) => {
        const system = item.system || 'Sin sistema';
        return (
          <button
            key={identity(item)}
            className="critical-chip"
            title={system}
            aria-label={`Quitar ${item.component} · ${system}`}
            onClick={() => toggleSelection(selected, item)}
          >
            <span>
              {item.component}
              <small>{system}</small>
            </span>
            <X size={13} />
          </button>
        );
      })}
    </div>
  );
}

function CriticalSelectionControls({
  filters,
  catalog,
  open,
  setOpen,
}: {
  filters: Filters;
  catalog: Catalog;
  open: boolean;
  setOpen: (value: boolean) => void;
}) {
  const { planned, selected, query, systems, pickerOffset } = filters;
  const [search, setSearch] = useQueryDraft(query, applySearch);
  const busy = catalog.isFetching || catalog.isPlaceholderData || search !== query;
  return (
    <>
      <div className="critical-controls">
        <FleetCriticalPicker
          open={open}
          planned={planned}
          catalog={catalog}
          busy={busy}
          selected={selected}
          systems={systems}
          search={search}
          offset={pickerOffset}
          onSearch={setSearch}
          onOpen={setOpen}
          onToggle={(item) => toggleSelection(selected, item)}
        />
        <label className="critical-scope">
          Origen
          <select
            aria-label="Origen de componentes"
            value={planned ? 'preventive_plan' : 'manual'}
            onChange={(event) => {
              setOpen(false);
              updateCriticalQuery({
                criticalScope: event.target.value === 'preventive_plan' ? 'preventive_plan' : null,
              });
            }}
          >
            <option value="manual">Selección manual</option>
            <option value="preventive_plan">Planes preventivos</option>
          </select>
        </label>
      </div>
      <SelectionChips selected={selected} planned={planned} />
      {catalog.error && !open && (
        <ErrorBox error={catalog.error} retry={() => void catalog.refetch()} />
      )}
    </>
  );
}

function options(values: string[] | undefined) {
  return (values || []).map((value) => ({ value, label: value }));
}

function CriticalResultsFilters({
  filters,
  data,
}: {
  filters: Filters;
  data?: FichaCriticalComparison;
}) {
  return (
    <FilterToolbar className="critical-filters">
      <MultiSelectFilter
        label="Familia"
        ariaLabel="Familia de la comparación"
        emptyLabel="Todas"
        options={options(data?.families)}
        selected={filters.family}
        onChange={(value) => updateCriticalQuery({ family: value })}
      />
      <MultiSelectFilter
        label="Estado operativo"
        ariaLabel="Estado operativo de la comparación"
        emptyLabel="Todos"
        options={options(data?.operational_statuses)}
        selected={filters.operational}
        onChange={(value) => updateCriticalQuery({ operationalStatus: value })}
      />
      <label>
        Ordenar por
        <select
          aria-label="Orden de la comparación"
          value={filters.sort}
          onChange={(event) => updateCriticalQuery({ sort: event.target.value })}
        >
          {(data?.sort_options || defaultSort).map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      </label>
      <button
        className="text-button"
        onClick={() =>
          updateCriticalQuery({ family: null, operationalStatus: null, sort: null, states: null })
        }
      >
        Limpiar filtros
      </button>
    </FilterToolbar>
  );
}

function toggleIncludedState(included: string[], value: string) {
  const next = included.includes(value)
    ? included.filter((item) => item !== value)
    : [...included, value];
  if (next.length) updateCriticalQuery({ states: next });
}

function CriticalResultsBar({
  included,
  comparison,
}: {
  included: string[];
  comparison: Comparison;
}) {
  return (
    <div className="critical-result-bar">
      <div className="critical-states" role="group" aria-label="Situación a incluir">
        {stateChoices.map((option) => (
          <button
            key={option.value}
            aria-pressed={included.includes(option.value)}
            onClick={() => toggleIncludedState(included, option.value)}
          >
            {option.label}
          </button>
        ))}
      </div>
      <span role="status">
        {comparison.query.isFetching
          ? 'Comparando…'
          : `${number(comparison.data?.total || 0)} buses`}
      </span>
    </div>
  );
}

function linked(location: string, path: string, values: Record<string, string>) {
  return path + '?' + new URLSearchParams({ ...values, partsReturn: location });
}

function vehicleLink(filters: Filters, padron: string, options: Record<string, string> = {}) {
  return linked(filters.location, '/app/flota/vehiculos/' + encodeURIComponent(padron), {
    vehicleCalculation: filters.calculation,
    ...options,
  });
}

function CriticalResultsTable({
  filters,
  comparison,
}: {
  filters: Filters;
  comparison: Comparison;
}) {
  const { query, results, busy } = comparison;
  if (query.error) return <ErrorBox error={query.error} retry={() => void query.refetch()} />;
  if (query.isPending || (!results && busy)) return <Empty title="Comparando componentes…" />;
  if (!results?.items.length) return <Empty title="No hay buses con esta selección" />;
  return (
    <FleetCriticalRows
      data={results}
      busy={busy}
      expanded={filters.expanded}
      vehicleLink={(padron) => vehicleLink(filters, padron)}
    />
  );
}

function criticalPage(value: number, resultsStart: RefObject<HTMLDivElement | null>) {
  updateCriticalQuery(
    { offset: String(value), criticalVehicle: null, ...criticalDetailQuery },
    false,
    true,
  );
  requestAnimationFrame(() => {
    resultsStart.current?.scrollIntoView({ block: 'start' });
    resultsStart.current?.focus({ preventScroll: true });
  });
}

function CriticalResults({
  filters,
  catalog,
  comparison,
}: {
  filters: Filters;
  catalog: Catalog;
  comparison: Comparison;
}) {
  const resultsStart = useRef<HTMLDivElement>(null);
  if (!filters.planned && !filters.selected.length)
    return <Empty title="Elige los componentes que quieres comparar" />;
  if (!filters.calculation)
    return (
      <Empty
        title={catalog.isPending ? 'Consultando publicación…' : 'No hay una publicación disponible'}
      />
    );
  return (
    <div className="critical-results">
      <CriticalResultsFilters filters={filters} data={comparison.data} />
      <CriticalResultsBar included={filters.states} comparison={comparison} />
      <div ref={resultsStart} tabIndex={-1}>
        <CriticalResultsTable filters={filters} comparison={comparison} />
      </div>
      <FleetPager
        limit={size}
        label="Paginación de la comparación"
        offset={filters.offset}
        total={comparison.results?.total || 0}
        busy={comparison.busy}
        onChange={(value) => criticalPage(value, resultsStart)}
      />
    </div>
  );
}

function CriticalDetailActions({
  filters,
  vehicle,
  detail,
}: {
  filters: Filters;
  vehicle: FichaCriticalVehicle;
  detail: FichaCriticalComponentItem;
}) {
  return (
    <div className="parts-evidence-actions">
      <PartsLink className="button secondary" href={vehicleLink(filters, vehicle.padron)}>
        Abrir ficha del bus <ArrowUpRight size={14} />
      </PartsLink>
      <PartsLink
        className="text-button"
        href={vehicleLink(filters, vehicle.padron, { vehicleSection: 'history' })}
      >
        Historial de salidas <ArrowUpRight size={14} />
      </PartsLink>
      <PartsLink
        className="text-button"
        href={linked(filters.location, '/app/catalogo/componentes/detalle', {
          entity_component: detail.component,
          entity_system: detail.system,
          section: 'frecuencias',
        })}
      >
        Configurar componente <ArrowUpRight size={14} />
      </PartsLink>
    </div>
  );
}

function CriticalDetail({ filters, comparison }: { filters: Filters; comparison: Comparison }) {
  if (comparison.query.isPlaceholderData) return null;
  const vehicle = comparison.results?.items.find((row) => row.padron === filters.detailPadron);
  const detail = vehicle?.components.find(
    (item) => item.component === filters.detailComponent && item.system === filters.detailSystem,
  );
  if (!vehicle || !detail) return null;
  return (
    <ComponentSheetDetail
      readOnly
      padron={vehicle.padron}
      item={detail}
      calculationId={filters.calculation}
      codeDescriptions={comparison.data?.code_descriptions}
      onClose={() => updateCriticalQuery(criticalDetailQuery, false)}
      actions={<CriticalDetailActions filters={filters} vehicle={vehicle} detail={detail} />}
    />
  );
}

export default function FleetCritical() {
  const location = useLocation();
  const filters = useMemo(() => readCriticalLocation(location), [location]);
  const [open, setOpen] = useState(false);
  const catalog = useCriticalCatalog(filters, open);
  useInitialCalculation(filters.calculation, catalog);
  const comparison = useComparison(filters);
  return (
    <section className="fleet-critical" aria-label="Comparar críticos">
      <CriticalHeader calculation={filters.calculation} busy={comparison.busy} />
      <CriticalSelectionControls
        filters={filters}
        catalog={catalog}
        open={open}
        setOpen={setOpen}
      />
      <CriticalResults filters={filters} catalog={catalog} comparison={comparison} />
      <CriticalDetail filters={filters} comparison={comparison} />
    </section>
  );
}
