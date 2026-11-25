import { FleetPager } from './FleetPager';
import { useEffect, useRef, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowUpRight, RefreshCw, X } from 'lucide-react';
import { appApi, number, type FichaComponentPanel, type FichaCriticalComparison } from './api';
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

const offsetOf = (raw: string | null) =>
  Number.isFinite(Number(raw)) ? Math.max(0, Math.floor(Number(raw))) : 0;
function applySearch(value: string) {
  updateCriticalQuery({ query: value || null, criticalPickerOffset: null }, false);
}

function selections(values: string[]): Selection[] {
  const result = new Map<string, Selection>();
  for (const raw of values) {
    try {
      const item = JSON.parse(raw);
      if (
        typeof item?.component === 'string' &&
        item.component.trim() &&
        item.component.length <= 200 &&
        typeof item.system === 'string' &&
        item.system.length <= 200
      )
        result.set(identity(item), { component: item.component, system: item.system });
    } catch {
      /* Ignore malformed navigation state. */
    }
  }
  return [...result.values()].slice(0, criticalSelectionLimit);
}
export default function FleetCritical() {
  const active = useViewActive();
  const location = useLocation(),
    params = new URL(location, window.location.origin).searchParams;
  const selected = selections(params.getAll('critical'));
  const planned = params.get('criticalScope') === 'preventive_plan';
  const calculation = params.get('criticalCalculation') || '';
  const query = params.get('query') || '',
    systems = params.getAll('system');
  const states = params.has('states')
    ? params.getAll('states').filter((value) => ['vencido', 'proximo', 'revisar'].includes(value))
    : ['vencido'];
  const included = states.length ? states : ['vencido'];
  const family = params.getAll('family'),
    operational = params.getAll('operationalStatus');
  const sort = ['priority', 'percent_desc', 'overdue_km_desc', 'padron_asc'].includes(
    params.get('sort') || '',
  )
    ? params.get('sort')!
    : 'priority';
  const offset = offsetOf(params.get('offset')),
    pickerOffset = offsetOf(params.get('criticalPickerOffset'));
  const expanded = params.getAll('criticalVehicle');
  const [search, setSearch] = useQueryDraft(query, applySearch);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const client = useQueryClient(),
    publication = usePublicationState();
  const resultsStart = useRef<HTMLDivElement>(null);
  const catalog = useQuery({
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
  useEffect(() => {
    if (!calculation && catalog.data?.calculation_id && !catalog.isPlaceholderData)
      updateCriticalQuery({ criticalCalculation: catalog.data.calculation_id }, false);
  }, [calculation, catalog.data?.calculation_id, catalog.isPlaceholderData]);
  const scope = criticalComparisonScope({
    calculation,
    planned,
    selected,
    family,
    operational,
    sort,
    states: included,
  });
  const comparison = useQuery({
    queryKey: ['fleet-critical', 'comparison', calculation, scope, offset],
    enabled: !!calculation && (planned || !!selected.length),
    staleTime: Infinity,
    queryFn: async ({ signal }) => {
      const request = new URLSearchParams(scope);
      request.set('offset', String(offset));
      request.set('limit', String(size));
      const data = await appApi<FichaCriticalComparison>(
        '/ficha/componentes/comparacion?' + request,
        {
          signal,
        },
      );
      return { scope, data };
    },
    placeholderData: (previous, prior) =>
      prior?.queryKey[2] === calculation ? previous : undefined,
  });
  const data = comparison.data?.data,
    results = comparison.data?.scope === scope ? data : undefined,
    busy = comparison.isFetching || comparison.isPlaceholderData;
  const catalogBusy = catalog.isFetching || catalog.isPlaceholderData || search !== query;
  const latest = publication.data?.publications.preventive_status?.calculation_id;
  async function refresh() {
    setRefreshing(true);
    try {
      const status = await publication.refetch(),
        id = status.data?.publications.preventive_status?.calculation_id;
      if (!active.current) return;
      if (id && id !== calculation)
        updateCriticalQuery({ criticalCalculation: id, criticalPickerOffset: null });
      else await client.invalidateQueries({ queryKey: ['fleet-critical'] });
    } finally {
      setRefreshing(false);
    }
  }
  function toggle(item: Selection) {
    const exists = selected.some((value) => identity(value) === identity(item));
    if (!exists && selected.length >= criticalSelectionLimit) return;
    updateCriticalQuery({
      critical: (exists
        ? selected.filter((value) => identity(value) !== identity(item))
        : [...selected, item]
      ).map((value) => JSON.stringify(value)),
    });
  }
  function page(value: number) {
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
  const detailVehicle = results?.items.find(
    (vehicle) => vehicle.padron === params.get('criticalPadron'),
  );
  const detail = detailVehicle?.components.find(
    (item) =>
      item.component === params.get('criticalComponent') &&
      item.system === (params.get('criticalSystem') || ''),
  );
  function linked(path: string, values: Record<string, string>) {
    return path + '?' + new URLSearchParams({ ...values, partsReturn: location });
  }
  return (
    <section className="fleet-critical" aria-label="Comparar críticos">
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
      <div className="critical-controls">
        <FleetCriticalPicker
          open={pickerOpen}
          planned={planned}
          catalog={catalog}
          busy={catalogBusy}
          selected={selected}
          systems={systems}
          search={search}
          offset={pickerOffset}
          onSearch={setSearch}
          onOpen={setPickerOpen}
          onToggle={toggle}
        />
        <label className="critical-scope">
          Origen
          <select
            aria-label="Origen de componentes"
            value={planned ? 'preventive_plan' : 'manual'}
            onChange={(event) => {
              setPickerOpen(false);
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
      {!planned && !!selected.length && (
        <div className="critical-selected" aria-label="Componentes seleccionados">
          {selected.map((item) => (
            <button
              key={identity(item)}
              className="critical-chip"
              title={item.system || 'Sin sistema'}
              aria-label={`Quitar ${item.component} · ${item.system || 'Sin sistema'}`}
              onClick={() => toggle(item)}
            >
              <span>
                {item.component}
                <small>{item.system || 'Sin sistema'}</small>
              </span>
              <X size={13} />
            </button>
          ))}
        </div>
      )}
      {catalog.error && !pickerOpen && (
        <ErrorBox error={catalog.error} retry={() => void catalog.refetch()} />
      )}
      {!planned && !selected.length ? (
        <Empty title="Elige los componentes que quieres comparar" />
      ) : !calculation ? (
        catalog.isPending ? (
          <Empty title="Consultando publicación…" />
        ) : (
          <Empty title="No hay una publicación disponible" />
        )
      ) : (
        <div className="critical-results">
          <FilterToolbar className="critical-filters">
            <MultiSelectFilter
              label="Familia"
              ariaLabel="Familia de la comparación"
              emptyLabel="Todas"
              options={(data?.families || []).map((value) => ({ value, label: value }))}
              selected={family}
              onChange={(value) => updateCriticalQuery({ family: value })}
            />
            <MultiSelectFilter
              label="Estado operativo"
              ariaLabel="Estado operativo de la comparación"
              emptyLabel="Todos"
              options={(data?.operational_statuses || []).map((value) => ({ value, label: value }))}
              selected={operational}
              onChange={(value) => updateCriticalQuery({ operationalStatus: value })}
            />
            <label>
              Ordenar por
              <select
                aria-label="Orden de la comparación"
                value={sort}
                onChange={(event) => updateCriticalQuery({ sort: event.target.value })}
              >
                {(
                  data?.sort_options || [{ value: 'priority', label: 'Más componentes vencidos' }]
                ).map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>
            <button
              className="text-button"
              onClick={() =>
                updateCriticalQuery({
                  family: null,
                  operationalStatus: null,
                  sort: null,
                  states: null,
                })
              }
            >
              Limpiar filtros
            </button>
          </FilterToolbar>
          <div className="critical-result-bar">
            <div className="critical-states" role="group" aria-label="Situación a incluir">
              {[
                { value: 'vencido', label: 'Vencidos' },
                { value: 'proximo', label: 'Próximos' },
                { value: 'revisar', label: 'Por revisar' },
              ].map((option) => (
                <button
                  key={option.value}
                  aria-pressed={included.includes(option.value)}
                  onClick={() => {
                    const next = included.includes(option.value)
                      ? included.filter((value) => value !== option.value)
                      : [...included, option.value];
                    if (next.length) updateCriticalQuery({ states: next });
                  }}
                >
                  {option.label}
                </button>
              ))}
            </div>
            <span role="status">
              {comparison.isFetching ? 'Comparando…' : `${number(data?.total || 0)} buses`}
            </span>
          </div>
          <div ref={resultsStart} tabIndex={-1}>
            {comparison.error ? (
              <ErrorBox error={comparison.error} retry={() => void comparison.refetch()} />
            ) : comparison.isPending || (!results && busy) ? (
              <Empty title="Comparando componentes…" />
            ) : !results?.items.length ? (
              <Empty title="No hay buses con esta selección" />
            ) : (
              <FleetCriticalRows
                data={results}
                busy={busy}
                expanded={expanded}
                vehicleLink={(padron) =>
                  linked('/app/flota/vehiculos/' + encodeURIComponent(padron), {
                    vehicleCalculation: calculation,
                  })
                }
              />
            )}
          </div>
          <FleetPager
            limit={size}
            label="Paginación de la comparación"
            offset={offset}
            total={results?.total || 0}
            busy={busy}
            onChange={(value) => page(value)}
          />
        </div>
      )}
      {detail && detailVehicle && !comparison.isPlaceholderData && (
        <ComponentSheetDetail
          readOnly
          padron={detailVehicle.padron}
          item={detail}
          calculationId={calculation}
          codeDescriptions={data?.code_descriptions}
          onClose={() => updateCriticalQuery(criticalDetailQuery, false)}
          actions={
            <div className="parts-evidence-actions">
              <PartsLink
                className="button secondary"
                href={linked('/app/flota/vehiculos/' + encodeURIComponent(detailVehicle.padron), {
                  vehicleCalculation: calculation,
                })}
              >
                Abrir ficha del bus <ArrowUpRight size={14} />
              </PartsLink>
              <PartsLink
                className="text-button"
                href={linked('/app/flota/vehiculos/' + encodeURIComponent(detailVehicle.padron), {
                  vehicleCalculation: calculation,
                  vehicleSection: 'history',
                })}
              >
                Historial de salidas <ArrowUpRight size={14} />
              </PartsLink>
              <PartsLink
                className="text-button"
                href={linked('/app/catalogo/componentes/detalle', {
                  entity_component: detail.component,
                  entity_system: detail.system,
                  section: 'frecuencias',
                })}
              >
                Configurar componente <ArrowUpRight size={14} />
              </PartsLink>
            </div>
          }
        />
      )}
    </section>
  );
}
