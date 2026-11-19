import { kilometers } from './distanceFormat';
import { Fragment, useEffect, useRef, useState } from 'react';
import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowUpRight, ChevronDown, ChevronRight, RefreshCw, Search, X } from 'lucide-react';
import {
  appApi,
  date,
  number,
  type FichaComponentPanel,
  type FichaCriticalComparison,
} from './api';
import { navigate, useLocation } from './navigation';
import { queryParams } from './queryFilters';
import { searchHint } from './textSearch';
import { Badge, Empty, ErrorBox } from './ui';
import { MultiSelectFilter } from './MultiSelectFilter';
import { FilterToolbar } from './FilterToolbar';
import { ComponentSheetDetail } from './ComponentEvidence';
import { PartsLink } from './FleetPartsNavigation';
import { usePublicationState } from './publicationState';
import { fichaStateLabel } from './fichaLabels';
import './styles/fleet-critical.css';

type Selection = { component: string; system: string };
const identity = (item: Selection) => JSON.stringify([item.component, item.system]);
const size = 25;
const offsetOf = (raw: string | null) =>
  Number.isFinite(Number(raw)) ? Math.max(0, Math.floor(Number(raw))) : 0;
const km = (value: number | null | undefined) => (value == null ? '—' : `${kilometers(value)} km`);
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
  return [...result.values()].slice(0, 20);
}
function Pager({
  offset,
  total,
  busy,
  onChange,
  label,
}: {
  offset: number;
  total: number;
  busy: boolean;
  onChange: (value: number) => void;
  label: string;
}) {
  return (
    <nav className="pagination" aria-label={label}>
      <span>
        {total && offset < total
          ? `${offset + 1}–${Math.min(offset + size, total)} de ${number(total)}`
          : '0 resultados'}
      </span>
      {(total > size || offset > 0) && (
        <div>
          <button
            className="button secondary"
            disabled={!offset || busy}
            onClick={() => onChange(Math.max(0, offset - size))}
          >
            Anterior
          </button>
          <button
            className="button secondary"
            disabled={offset + size >= total || busy}
            onClick={() => onChange(offset + size)}
          >
            Siguiente
          </button>
        </div>
      )}
    </nav>
  );
}

export default function FleetCritical() {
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
  const [search, setSearch] = useState(query);
  const [pickerOpen, setPickerOpen] = useState(false);
  const pickerRoot = useRef<HTMLDivElement>(null);
  const pickerTrigger = useRef<HTMLButtonElement>(null);
  const searchInput = useRef<HTMLInputElement>(null);
  function closePicker(focus = false) {
    setPickerOpen(false);
    if (focus) pickerTrigger.current?.focus();
  }
  useEffect(() => {
    if (!pickerOpen) return;
    searchInput.current?.focus();
    const outside = (event: PointerEvent) => {
      if (!pickerRoot.current?.contains(event.target as Node)) closePicker();
    };
    document.addEventListener('pointerdown', outside);
    return () => document.removeEventListener('pointerdown', outside);
  }, [pickerOpen]);
  const [refreshing, setRefreshing] = useState(false);
  const client = useQueryClient(),
    publication = usePublicationState();
  const resultsStart = useRef<HTMLDivElement>(null),
    pickerStart = useRef<HTMLDivElement>(null);
  function update(patch: Record<string, string | string[] | null>, reset = true, push = false) {
    const target = new URL(window.location.href);
    if (reset)
      for (const key of [
        'offset',
        'criticalVehicle',
        'criticalPadron',
        'criticalComponent',
        'criticalSystem',
      ])
        target.searchParams.delete(key);
    for (const [key, value] of Object.entries(patch)) {
      target.searchParams.delete(key);
      if (value != null)
        for (const entry of Array.isArray(value) ? value : [value])
          target.searchParams.append(key, entry);
    }
    navigate(target.pathname + target.search, false, !push);
  }
  useEffect(() => setSearch(query), [query]);
  useEffect(() => {
    if (search === query) return;
    const timer = setTimeout(
      () => update({ query: search || null, criticalPickerOffset: null }, false),
      250,
    );
    return () => clearTimeout(timer);
  }, [search, query]);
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
    placeholderData: keepPreviousData,
  });
  useEffect(() => {
    if (!calculation && catalog.data?.calculation_id && !catalog.isPlaceholderData)
      update({ criticalCalculation: catalog.data.calculation_id }, false);
  }, [calculation, catalog.data?.calculation_id, catalog.isPlaceholderData]);
  const comparison = useQuery({
    queryKey: [
      'fleet-critical',
      'comparison',
      calculation,
      planned,
      selected,
      included,
      family,
      operational,
      sort,
      offset,
    ],
    enabled: !!calculation && (planned || !!selected.length),
    staleTime: Infinity,
    queryFn: ({ signal }) => {
      const request = queryParams({
        calculation_id: calculation,
        family,
        operational_status: operational,
        sort,
        offset: String(offset),
        limit: String(size),
      });
      if (planned) request.set('scope', 'preventive_plan');
      else
        for (const item of selected) {
          request.append('component', item.component);
          request.append('system', item.system);
        }
      for (const value of included) request.append('states', value);
      return appApi<FichaCriticalComparison>('/ficha/componentes/comparacion?' + request, {
        signal,
      });
    },
    placeholderData: keepPreviousData,
  });
  const data = comparison.data,
    busy = comparison.isFetching || comparison.isPlaceholderData;
  const catalogBusy = catalog.isFetching || catalog.isPlaceholderData || search !== query;
  const latest = publication.data?.publications.preventive_status?.calculation_id;
  async function refresh() {
    setRefreshing(true);
    try {
      const status = await publication.refetch(),
        id = status.data?.publications.preventive_status?.calculation_id;
      if (id && id !== calculation) update({ criticalCalculation: id, criticalPickerOffset: null });
      else await client.invalidateQueries({ queryKey: ['fleet-critical'] });
    } finally {
      setRefreshing(false);
    }
  }
  function toggle(item: Selection) {
    const exists = selected.some((value) => identity(value) === identity(item));
    if (!exists && selected.length >= 20) return;
    update({
      critical: (exists
        ? selected.filter((value) => identity(value) !== identity(item))
        : [...selected, item]
      ).map((value) => JSON.stringify(value)),
    });
  }
  function page(value: number, picker = false) {
    update(
      picker
        ? { criticalPickerOffset: String(value) }
        : {
            offset: String(value),
            criticalVehicle: null,
            criticalPadron: null,
            criticalComponent: null,
            criticalSystem: null,
          },
      false,
      true,
    );
    requestAnimationFrame(() => {
      const target = picker ? pickerStart.current : resultsStart.current;
      if (!picker) target?.scrollIntoView({ block: 'start' });
      target?.focus({ preventScroll: true });
    });
  }
  const detailVehicle = data?.items.find(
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
        <div
          className="critical-picker"
          ref={pickerRoot}
          onBlur={(event) => {
            if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget))
              closePicker();
          }}
          onKeyDown={(event) => {
            if (event.key === 'Escape' && pickerOpen && !event.defaultPrevented) {
              event.preventDefault();
              event.stopPropagation();
              closePicker(true);
            }
          }}
        >
          <span className="filter-label" id="critical-picker-label">
            Componentes
          </span>
          <button
            className="critical-picker-trigger"
            type="button"
            ref={pickerTrigger}
            aria-label="Elegir componentes"
            aria-haspopup="dialog"
            aria-expanded={pickerOpen}
            aria-controls={pickerOpen ? 'critical-picker-popover' : undefined}
            disabled={planned}
            onClick={() => setPickerOpen(!pickerOpen)}
            onKeyDown={(event) => {
              if (event.key === 'ArrowDown') {
                event.preventDefault();
                setPickerOpen(true);
              }
            }}
          >
            <span>
              {planned
                ? 'Componentes de planes preventivos'
                : selected.length
                  ? `${selected.length} ${selected.length === 1 ? 'seleccionado' : 'seleccionados'}`
                  : 'Seleccionar componentes…'}
            </span>
            <ChevronDown size={17} />
          </button>
          {pickerOpen && !planned && (
            <div
              id="critical-picker-popover"
              role="dialog"
              aria-label="Seleccionar componentes críticos"
              className="critical-picker-popover"
            >
              <div className="critical-picker-header">
                <strong>Elegir componentes</strong>
                <button
                  type="button"
                  className="icon-button"
                  aria-label="Cerrar selector de componentes"
                  onClick={() => closePicker(true)}
                >
                  <X size={16} />
                </button>
              </div>
              <div className="critical-picker-body">
                {!planned && (
                  <>
                    <div className="critical-picker-filters">
                      <div className="input-icon">
                        <Search size={16} />
                        <input
                          ref={searchInput}
                          aria-label="Buscar componente crítico"
                          title={searchHint}
                          placeholder="Buscar componente…"
                          maxLength={100}
                          value={search}
                          onChange={(event) => setSearch(event.target.value)}
                        />
                      </div>
                      <MultiSelectFilter
                        label="Sistema"
                        ariaLabel="Sistema de componentes críticos"
                        emptyLabel="Todos"
                        options={(catalog.data?.systems || []).map((value) => ({
                          value,
                          label: value,
                        }))}
                        selected={systems}
                        onChange={(value) =>
                          update({ system: value, criticalPickerOffset: null }, false)
                        }
                      />
                      <button
                        className="text-button"
                        onClick={() => {
                          setSearch('');
                          update({ query: null, system: null, criticalPickerOffset: null }, false);
                        }}
                      >
                        Limpiar búsqueda
                      </button>
                    </div>
                    <div ref={pickerStart} tabIndex={-1}>
                      {catalog.error ? (
                        <ErrorBox error={catalog.error} retry={() => void catalog.refetch()} />
                      ) : catalog.isPending ? (
                        <Empty title="Cargando componentes…" />
                      ) : !catalog.data?.items.length ? (
                        <Empty title="No hay componentes con esta búsqueda" />
                      ) : (
                        <div
                          className="critical-options"
                          role="group"
                          aria-label="Elegir componentes críticos"
                          aria-busy={catalogBusy}
                        >
                          {catalog.data.items.map((item) => {
                            const checked = selected.some(
                              (value) => identity(value) === identity(item),
                            );
                            return (
                              <label key={identity(item)}>
                                <input
                                  type="checkbox"
                                  aria-label={`${item.component} · ${item.system || 'Sin sistema'}`}
                                  checked={checked}
                                  disabled={catalogBusy || (!checked && selected.length >= 20)}
                                  onChange={() => toggle(item)}
                                />
                                <span>
                                  <strong>{item.component}</strong>
                                  <small>{item.system || 'Sin sistema'}</small>
                                </span>
                              </label>
                            );
                          })}
                        </div>
                      )}
                    </div>
                    <Pager
                      label="Paginación de componentes críticos"
                      offset={pickerOffset}
                      total={catalog.data?.total || 0}
                      busy={catalogBusy}
                      onChange={(value) => page(value, true)}
                    />
                    <div className="critical-picker-footer">
                      <span role="status">
                        {selected.length === 20
                          ? 'Máximo de 20 componentes.'
                          : `${selected.length} de 20 seleccionados`}
                      </span>
                      <button className="button primary" onClick={() => closePicker(true)}>
                        Listo
                      </button>
                    </div>
                  </>
                )}
              </div>
            </div>
          )}
        </div>
        <label className="critical-scope">
          Origen
          <select
            aria-label="Origen de componentes"
            value={planned ? 'preventive_plan' : 'manual'}
            onChange={(event) => {
              closePicker();
              update({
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
              onChange={(value) => update({ family: value })}
            />
            <MultiSelectFilter
              label="Estado operativo"
              ariaLabel="Estado operativo de la comparación"
              emptyLabel="Todos"
              options={(data?.operational_statuses || []).map((value) => ({ value, label: value }))}
              selected={operational}
              onChange={(value) => update({ operationalStatus: value })}
            />
            <label>
              Ordenar por
              <select
                aria-label="Orden de la comparación"
                value={sort}
                onChange={(event) => update({ sort: event.target.value })}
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
                update({ family: null, operationalStatus: null, sort: null, states: null })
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
                    if (next.length) update({ states: next });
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
            ) : comparison.isPending ? (
              <Empty title="Comparando componentes…" />
            ) : !data?.items.length ? (
              <Empty title="No hay buses con esta selección" />
            ) : (
              <div className="table-scroll">
                <table
                  className="critical-table"
                  aria-label="Comparación de buses"
                  aria-busy={busy}
                >
                  <thead>
                    <tr>
                      <th scope="col">Bus</th>
                      <th scope="col">Situación</th>
                      <th scope="col">Mayor exceso</th>
                      <th scope="col">Mayor desfase</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.items.map((vehicle) => {
                      const open = expanded.includes(vehicle.padron);
                      return (
                        <Fragment key={vehicle.padron}>
                          <tr
                            className={`critical-bus-row${open ? ' is-expanded' : ''}`}
                            onClick={(event) => {
                              if (busy) return;
                              event.currentTarget
                                .querySelector('button')
                                ?.focus({ preventScroll: true });
                              update(
                                {
                                  criticalVehicle: open
                                    ? expanded.filter((value) => value !== vehicle.padron)
                                    : [...expanded, vehicle.padron],
                                },
                                false,
                                true,
                              );
                            }}
                          >
                            <td>
                              <button
                                className="critical-row-open"
                                aria-expanded={open}
                                aria-controls={`critical-bus-${vehicle.padron}`}
                                disabled={busy}
                              >
                                Padrón {vehicle.padron}
                              </button>
                              <small>
                                {vehicle.family || 'Sin familia'} ·{' '}
                                {vehicle.operational_status || 'Sin estado operativo'}
                              </small>
                            </td>
                            <td>
                              <strong className={vehicle.overdue_count ? 'critical-overdue' : ''}>
                                {number(vehicle.overdue_count)}{' '}
                                {vehicle.overdue_count === 1 ? 'vencido' : 'vencidos'}
                              </strong>
                              {(!!vehicle.upcoming_count || !!vehicle.review_count) && (
                                <small>
                                  {[
                                    vehicle.upcoming_count
                                      ? `${number(vehicle.upcoming_count)} próximos`
                                      : '',
                                    vehicle.review_count
                                      ? `${number(vehicle.review_count)} por revisar`
                                      : '',
                                  ]
                                    .filter(Boolean)
                                    .join(' · ')}
                                </small>
                              )}
                            </td>
                            <td
                              className={
                                vehicle.worst_overdue_km != null && vehicle.worst_overdue_km > 0
                                  ? 'critical-overdue'
                                  : ''
                              }
                            >
                              {km(vehicle.worst_overdue_km)}
                            </td>
                            <td>
                              <div className="critical-bus-end">
                                <span>
                                  {vehicle.worst_excess_percent == null
                                    ? '—'
                                    : `+${number(vehicle.worst_excess_percent)} %`}
                                </span>
                                <ChevronDown
                                  size={17}
                                  className={open ? 'is-open' : ''}
                                  aria-hidden="true"
                                />
                              </div>
                            </td>
                          </tr>
                          <tr
                            hidden={!open}
                            id={`critical-bus-${vehicle.padron}`}
                            className="critical-expanded"
                          >
                            <td colSpan={4}>
                              <div className="critical-bus-actions">
                                <span>
                                  {vehicle.matched_count} de {data.selection_count} componentes
                                  relacionados
                                </span>
                                <PartsLink
                                  className="text-button"
                                  href={linked(
                                    '/app/flota/vehiculos/' + encodeURIComponent(vehicle.padron),
                                    { vehicleCalculation: calculation },
                                  )}
                                >
                                  Abrir ficha del bus <ArrowUpRight size={14} />
                                </PartsLink>
                              </div>
                              <table
                                className="critical-pieces"
                                aria-label={`Componentes del padrón ${vehicle.padron}`}
                              >
                                <thead>
                                  <tr>
                                    <th scope="col">Componente / producto</th>
                                    <th scope="col">Estado</th>
                                    <th scope="col">Recorrido / frecuencia</th>
                                    <th scope="col">Vida consumida</th>
                                    <th scope="col">Saldo</th>
                                  </tr>
                                </thead>
                                <tbody>
                                  {vehicle.components.map((item) => (
                                    <tr
                                      key={identity(item)}
                                      onClick={(event) => {
                                        if (busy) return;
                                        event.stopPropagation();
                                        event.currentTarget
                                          .querySelector('button')
                                          ?.focus({ preventScroll: true });
                                        update(
                                          {
                                            criticalPadron: vehicle.padron,
                                            criticalComponent: item.component,
                                            criticalSystem: item.system,
                                          },
                                          false,
                                          true,
                                        );
                                      }}
                                    >
                                      <td>
                                        <button
                                          className="critical-row-open"
                                          aria-label={`Abrir ${item.component} · ${item.system || 'Sin sistema'} del padrón ${vehicle.padron}`}
                                          disabled={busy}
                                        >
                                          {item.component}
                                        </button>
                                        <small>{item.system || 'Sin sistema'}</small>
                                        {item.progress.evidence?.codes.map((code) => (
                                          <span className="critical-product" key={code}>
                                            {data.code_descriptions?.[code] ||
                                              'Descripción no disponible'}
                                          </span>
                                        ))}
                                        {item.progress.evidence && (
                                          <small>{date(item.progress.evidence.date)}</small>
                                        )}
                                      </td>
                                      <td>
                                        <Badge>{fichaStateLabel(item.state)}</Badge>
                                      </td>
                                      <td>
                                        {km(item.progress.distance_km)}
                                        <small>
                                          {item.progress.frequency_km == null
                                            ? 'Sin frecuencia definida'
                                            : `Referencia: ${km(item.progress.frequency_km)}`}
                                        </small>
                                      </td>
                                      <td>
                                        {item.progress.percent == null
                                          ? '—'
                                          : `${number(item.progress.percent)} %`}
                                      </td>
                                      <td>
                                        <div className="critical-piece-end">
                                          <span
                                            className={
                                              item.progress.over_plan ? 'critical-overdue' : ''
                                            }
                                          >
                                            {item.progress.remaining_km == null
                                              ? '—'
                                              : `${km(Math.abs(item.progress.remaining_km))} ${item.progress.over_plan ? 'de exceso' : 'restantes'}`}
                                          </span>
                                          <ChevronRight size={16} />
                                        </div>
                                      </td>
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            </td>
                          </tr>
                        </Fragment>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
          <Pager
            label="Paginación de la comparación"
            offset={offset}
            total={data?.total || 0}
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
          onClose={() =>
            update({ criticalPadron: null, criticalComponent: null, criticalSystem: null }, false)
          }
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
