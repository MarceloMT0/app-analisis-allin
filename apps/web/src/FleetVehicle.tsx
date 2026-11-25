import { kilometers } from './distanceFormat';
import { SiteFilter, SiteLabels } from './SiteFilter';
import { useEffect, useMemo, useRef, useState } from 'react';
import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ArrowLeft,
  ArrowUpRight,
  ChevronDown,
  ChevronRight,
  Plus,
  RefreshCw,
  Search,
} from 'lucide-react';
import { appApi, date, number, type FichaDetail, type VehicleSheetComponent } from './api';
import { navigate, useLocation } from './navigation';
import { textSearch, searchHint } from './textSearch';
import { fichaStateLabel } from './fichaLabels';
import { Badge, DetailTabs, Empty, ErrorBox, Modal } from './ui';
import { FilterToolbar } from './FilterToolbar';
import { MultiSelectFilter } from './MultiSelectFilter';
import { ComponentSheetDetail } from './ComponentEvidence';
import { VehicleTechnicalPanel } from './TechnicalCompatibility';
import { VehicleSystemTiles, FichaAssetIcon } from './VehicleModules';
import { PartsLink } from './FleetPartsNavigation';
import { usePublicationState } from './publicationState';
import { hasDrafts } from './navigationBlocker';
import { InterventionForm, type RecordRow } from './Interventions';
import './styles/fleet-vehicle.css';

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
const size = 25;
const quantity = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 6 });
const offsetOf = (value: string | null) =>
  Number.isFinite(Number(value)) ? Math.max(0, Math.floor(Number(value))) : 0;
const km = (value: number | null | undefined) => (value == null ? '—' : `${kilometers(value)} km`);
type Output = {
  sites?: string[];
  id: number;
  date: string;
  description: string;
  code: string;
  component: string;
  system: string;
  work_order: string;
  quantity: number;
  unit: string;
  odometer_km: number | null;
};
type Outputs = {
  items: Output[];
  total: number;
  calculation_id: string;
  calculated_at: string | null;
};

function Pages({
  offset,
  total,
  more,
  busy,
  onChange,
}: {
  offset: number;
  total?: number;
  more?: boolean;
  busy: boolean;
  onChange: (value: number) => void;
}) {
  return (
    <nav className="pagination" aria-label="Paginación de la ficha del bus">
      <span>
        {total != null
          ? total && offset < total
            ? `${offset + 1}–${Math.min(offset + size, total)} de ${number(total)}`
            : '0 resultados'
          : `Página ${Math.floor(offset / size) + 1}`}
      </span>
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
          disabled={busy || (total != null ? offset + size >= total : !more)}
          onClick={() => onChange(offset + size)}
        >
          Siguiente
        </button>
      </div>
    </nav>
  );
}

export default function FleetVehicle({ padron, onBack }: { padron: string; onBack: () => void }) {
  const location = useLocation(),
    params = new URL(location, window.location.origin).searchParams;
  const section =
    params.get('vehicleSection') === 'technical'
      ? 'technical'
      : params.get('vehicleSection') === 'history'
        ? 'history'
        : 'summary';
  const calculation = params.get('vehicleCalculation') || '';
  const [technicalVisited, setTechnicalVisited] = useState(section === 'technical');
  useEffect(() => {
    if (section === 'technical') setTechnicalVisited(true);
  }, [section]);
  const [nextPadron, setNextPadron] = useState(padron);
  const [workComponent, setWorkComponent] = useState<VehicleSheetComponent | null>(null);
  const client = useQueryClient(),
    publication = usePublicationState();
  const componentQuery = params.get('busQuery') || '',
    systems = params.getAll('busSystem'),
    states = params.getAll('busState');
  const all = params.get('busAll') === '1',
    offset = offsetOf(params.get('busOffset'));
  const focusedSystem = params.get('busFocusedSystem') || '';
  const filtersActive = Boolean(all || componentQuery.trim() || systems.length || states.length);
  const history = params.get('busHistory') === 'interventions' ? 'interventions' : 'outputs';
  const historyQuery = params.get('busHistoryQuery') || '',
    historyOffset = offsetOf(
      params.get(history === 'outputs' ? 'busHistoryOffset' : 'busWorkOffset'),
    );
  const [search, setSearch] = useState(historyQuery);
  const start = useRef<HTMLElement>(null);
  const tileStart = useRef<HTMLDivElement>(null);
  const historyStart = useRef<HTMLDivElement>(null);
  function update(patch: Record<string, string | string[] | null>, replace = true) {
    const target = new URL(window.location.href);
    for (const [key, value] of Object.entries(patch)) {
      target.searchParams.delete(key);
      if (value != null)
        for (const entry of Array.isArray(value) ? value : [value])
          if (entry !== '') target.searchParams.append(key, entry);
    }
    // Local panels stay mounted, including an in-progress technical correction.
    navigate(target.pathname + target.search, false, replace, true);
  }
  const key = ['fleet-vehicle', padron, calculation];
  const detail = useQuery({
    queryKey: key,
    staleTime: Infinity,
    queryFn: ({ signal }) =>
      appApi<FichaDetail>(
        `/ficha/padrones/${encodeURIComponent(padron)}?${new URLSearchParams(calculation ? { calculation_id: calculation } : {})}`,
        { signal },
      ),
  });
  const data = detail.data,
    sheet = data?.component_sheet;
  useEffect(() => {
    if (!calculation && data?.calculation_id) {
      client.setQueryData(['fleet-vehicle', padron, data.calculation_id], data);
      update({ vehicleCalculation: data.calculation_id });
    }
    if (data)
      try {
        sessionStorage.setItem('allin.ficha.last-padron', padron);
      } catch {
        /* optional storage */
      }
  }, [calculation, data?.calculation_id, padron]);
  useEffect(() => {
    setSearch(historyQuery);
  }, [historyQuery]);
  useEffect(() => {
    if (search === historyQuery) return;
    const timer = setTimeout(
      () =>
        update({ busHistoryQuery: search, busHistoryOffset: null, busOutput: null, busWork: null }),
      250,
    );
    return () => clearTimeout(timer);
  }, [search, historyQuery]);
  const latest = publication.data?.publications?.preventive_status?.calculation_id;
  const [refreshing, setRefreshing] = useState(false);
  async function refresh() {
    setRefreshing(true);
    try {
      const status = await publication.refetch(),
        id = status.data?.publications?.preventive_status?.calculation_id;
      if (id && id !== calculation)
        update({
          vehicleCalculation: id,
          busOffset: null,
          busHistoryOffset: null,
          busPiece: null,
          busPieceSystem: null,
        });
      else await detail.refetch();
      await client.invalidateQueries({ queryKey: ['fleet-vehicle-history', padron] });
      if (!hasDrafts()) await client.invalidateQueries({ queryKey: ['technical-profile', padron] });
    } finally {
      setRefreshing(false);
    }
  }
  const filteredComponents = useMemo(() => {
    const match = textSearch(componentQuery);
    return (sheet?.components || [])
      .filter(
        (item) =>
          (!states.length || states.includes(item.state)) &&
          (!systems.length || systems.includes(item.system || 'Sin sistema')) &&
          match.fields(
            [
              item.component,
              item.system,
              ...item.catalog_codes,
              ...item.catalog_codes.map((code) => data?.code_descriptions?.[code] || ''),
            ],
            true,
          ),
      )
      .sort(
        (a, b) =>
          statesOrder.indexOf(a.state) - statesOrder.indexOf(b.state) ||
          a.component.localeCompare(b.component, 'es'),
      );
  }, [sheet, componentQuery, systems.join('\0'), states.join('\0'), data?.code_descriptions]);
  const groups = useMemo(() => {
    const grouped = new Map<string, VehicleSheetComponent[]>();
    for (const item of filteredComponents) {
      const name = item.system || 'Sin sistema';
      const group = grouped.get(name);
      if (group) group.push(item);
      else grouped.set(name, [item]);
    }
    return [...grouped]
      .map(([name, items]) => ({
        name,
        items,
        attentionCount: items.filter((item) => attention.has(item.state)).length,
        counts: statesOrder
          .map((value) => ({ value, count: items.filter((item) => item.state === value).length }))
          .filter((entry) => entry.count > 0),
      }))
      .sort((a, b) => b.attentionCount - a.attentionCount || a.name.localeCompare(b.name, 'es'));
  }, [filteredComponents]);
  const items = focusedSystem
    ? filteredComponents.filter((item) => (item.system || 'Sin sistema') === focusedSystem)
    : filtersActive
      ? filteredComponents
      : filteredComponents.filter((item) => attention.has(item.state));
  const attentionOnly = !focusedSystem && !filtersActive;
  function chooseSystem(name: string | null) {
    update(
      { busFocusedSystem: name, busOffset: null, busPiece: null, busPieceSystem: null },
      false,
    );
    requestAnimationFrame(() => {
      const target = name ? start.current : tileStart.current;
      target?.scrollIntoView({ block: 'nearest' });
      if (name) target?.focus({ preventScroll: true });
      else tileStart.current?.querySelector('button')?.focus({ preventScroll: true });
    });
  }
  const selected = sheet?.components.find(
    (item) =>
      item.component === params.get('busPiece') &&
      item.system === (params.get('busPieceSystem') || ''),
  );
  const outputs = useQuery({
    queryKey: [
      'fleet-vehicle-history',
      padron,
      'outputs',
      calculation,
      historyQuery,
      historyOffset,
      params.getAll('site').join('|'),
    ],
    enabled: section === 'history' && history === 'outputs' && !!calculation && !!data,
    staleTime: Infinity,
    placeholderData: keepPreviousData,
    queryFn: ({ signal }) =>
      appApi<Outputs>(
        `/ficha/padrones/${encodeURIComponent(padron)}/salidas?${new URLSearchParams([['calculation_id', calculation], ['query', historyQuery], ['offset', String(historyOffset)], ['limit', String(size)], ...params.getAll('site').map((v) => ['site', v])])}`,
        { signal },
      ),
  });
  const works = useQuery({
    queryKey: ['fleet-vehicle-history', padron, 'interventions', historyOffset],
    enabled: section === 'history' && history === 'interventions' && !!data,
    staleTime: 0,
    placeholderData: keepPreviousData,
    queryFn: ({ signal }) =>
      appApi<{ items: RecordRow[]; has_more: boolean }>(
        `/ficha/intervenciones?${new URLSearchParams({ padron, offset: String(historyOffset), limit: String(size) })}`,
        { signal },
      ),
  });
  function openPart(item: VehicleSheetComponent, row?: HTMLTableRowElement) {
    row?.querySelector<HTMLButtonElement>('.fleet-part-open')?.focus({ preventScroll: true });
    update({ busPiece: item.component, busPieceSystem: item.system }, false);
  }
  const query = history === 'outputs' ? outputs : works;
  const record =
    section !== 'history' || query.isFetching || query.isPlaceholderData
      ? null
      : history === 'outputs'
        ? outputs.data?.items.find((row) => String(row.id) === params.get('busOutput'))
        : works.data?.items.find((row) => row.id === params.get('busWork'));
  function page(value: number, historyPage = false) {
    update({
      [historyPage ? (history === 'outputs' ? 'busHistoryOffset' : 'busWorkOffset') : 'busOffset']:
        String(value),
      busPiece: null,
      busPieceSystem: null,
      busOutput: null,
      busWork: null,
    });
    requestAnimationFrame(() => {
      const target = historyPage ? historyStart.current : start.current;
      target?.scrollIntoView({ block: 'start' });
      target?.focus({ preventScroll: true });
    });
  }
  const catalogLink = (item: VehicleSheetComponent) =>
    '/app/catalogo/componentes/detalle?' +
    new URLSearchParams({
      entity_component: item.component,
      entity_system: item.system,
      vehicleReturn: location,
      section: 'frecuencias',
    });
  return (
    <section className="fleet-vehicle" aria-label={`Ficha del padrón ${padron}`}>
      <div className="fleet-bus-toolbar">
        <button
          className="text-button"
          aria-label="Vehículos"
          title="Volver a la lista de vehículos"
          onClick={onBack}
        >
          <ArrowLeft size={15} /> Vehículos
        </button>
        <button
          className="button secondary"
          aria-label="Actualizar datos"
          title="Actualizar datos"
          disabled={refreshing || detail.isFetching}
          onClick={() => void refresh()}
        >
          <RefreshCw size={15} /> Actualizar datos
        </button>
      </div>
      <div className="fleet-bus-cover">
        <img
          className="fleet-bus-art"
          src="/assets/ficha-modular/bus-urbano-768.webp"
          srcSet="/assets/ficha-modular/bus-urbano-384.webp 384w, /assets/ficha-modular/bus-urbano-768.webp 768w"
          sizes="(max-width: 760px) 90px, 110px"
          alt=""
          width={1536}
          height={1024}
        />
        <header className="fleet-bus-heading">
          <div>
            <div className="fleet-bus-title-line">
              <h1>Padrón {data?.vehicle.padron || padron}</h1>
              <details
                className="fleet-padron-switch"
                onKeyDown={(event) => {
                  if (event.key === 'Escape') {
                    event.stopPropagation();
                    event.currentTarget.open = false;
                    event.currentTarget.querySelector('summary')?.focus();
                  }
                }}
                onBlur={(event) => {
                  if (!event.currentTarget.contains(event.relatedTarget))
                    event.currentTarget.open = false;
                }}
              >
                <summary>
                  Cambiar padrón <ChevronDown size={14} aria-hidden="true" />
                </summary>
                <form
                  data-navigation-form
                  onSubmit={(event) => {
                    event.preventDefault();
                    if (nextPadron.trim())
                      navigate(
                        '/app/flota/vehiculos/' + encodeURIComponent(nextPadron.trim()),
                        false,
                      );
                  }}
                >
                  <label htmlFor="fleet-padron">Padrón</label>
                  <input
                    id="fleet-padron"
                    value={nextPadron}
                    onChange={(event) => setNextPadron(event.target.value)}
                    placeholder="Padrón exacto"
                  />
                  <button className="button secondary" aria-label="Abrir ficha">
                    Abrir
                  </button>
                </form>
              </details>
            </div>
            {data && (
              <>
                <p>
                  {data.vehicle.plate || 'Sin placa'} · {data.vehicle.family || 'Sin familia'}
                </p>
                <p>
                  {[data.vehicle.brand, data.vehicle.manufacture_year, data.vehicle.fuel]
                    .filter(Boolean)
                    .join(' · ') || 'Sin datos adicionales'}
                </p>
                <div className="fleet-bus-badges">
                  <Badge>{data.vehicle.operational_status}</Badge>
                  <Badge>{data.vehicle.preventive_state}</Badge>
                </div>
              </>
            )}
          </div>
        </header>
        {data && (
          <div className="fleet-bus-summary" role="group" aria-label="Resumen del padrón">
            <div>
              <span>
                <FichaAssetIcon name="kilometraje" /> Kilometraje acumulado
              </span>
              <strong>{km(sheet?.current_odometer_km)}</strong>
              <small>Lectura: {date(sheet?.last_reading_date)}</small>
            </div>
            <div>
              <span>
                <FichaAssetIcon name="mantenimiento" /> Próximo mantenimiento
              </span>
              <strong>{data.vehicle.next_maintenance_type || '—'}</strong>
              <small>
                {data.vehicle.overdue_special
                  ? data.vehicle.overdue_special.distance_since_last_mp_km == null
                    ? 'Sin kilometraje del último MP'
                    : `${km(data.vehicle.overdue_special.distance_since_last_mp_km)} desde el último MP`
                  : data.vehicle.remaining_km == null
                    ? 'Sin kilometraje de referencia'
                    : `${km(data.vehicle.remaining_km)} restantes`}
              </small>
            </div>
            <div>
              <span>
                <FichaAssetIcon name="evidencia" /> Componentes relacionados
              </span>
              <strong>{number(sheet?.components.length)}</strong>
            </div>
            <button
              className="fleet-bus-attention"
              onClick={() =>
                update(
                  {
                    vehicleSection: 'summary',
                    busAll: null,
                    busState: null,
                    busOffset: null,
                    busFocusedSystem: null,
                    busQuery: null,
                    busSystem: null,
                    busPiece: null,
                    busPieceSystem: null,
                  },
                  false,
                )
              }
            >
              <span>
                <FichaAssetIcon name="atencion" /> Por atender
              </span>
              <strong>{number(data.vehicle.component_attention_count)}</strong>
              <small>Vencidos, próximos o por revisar</small>
            </button>
            <div>
              <span>
                <FichaAssetIcon name="fecha" /> Datos al
              </span>
              <strong className="fleet-bus-cutoff">{date(sheet?.cutoff_date)}</strong>
            </div>
          </div>
        )}
      </div>
      {detail.error && <ErrorBox error={detail.error} retry={() => void detail.refetch()} />}
      {detail.isPending && <Empty title="Cargando ficha del bus…" />}
      {data && (
        <>
          {latest && calculation && latest !== calculation && (
            <div className="notice fleet-bus-new">
              <span>Hay nuevos resultados publicados.</span>
              <button className="text-button" disabled={refreshing} onClick={() => void refresh()}>
                Actualizar resultados
              </button>
            </div>
          )}
          <DetailTabs
            id="fleet-bus-sections"
            label="Secciones de la ficha"
            value={section}
            options={[
              { value: 'summary', label: 'Resumen' },
              { value: 'history', label: 'Historial' },
              { value: 'technical', label: 'Datos técnicos' },
            ]}
            onChange={(value) => {
              if (value === 'technical') setTechnicalVisited(true);
              update(
                {
                  vehicleSection: value,
                  busPiece: null,
                  busPieceSystem: null,
                  busOutput: null,
                  busWork: null,
                },
                false,
              );
            }}
          />
          <div
            role="tabpanel"
            id="fleet-bus-sections-summary-panel"
            aria-labelledby="fleet-bus-sections-summary"
            hidden={section !== 'summary'}
          >
            {!sheet ? (
              <Empty title="Aún no hay componentes calculados para este bus" />
            ) : (
              <div className="fleet-bus-content fleet-bus-overview">
                <FilterToolbar className="fleet-bus-filters">
                  <label>
                    Buscar componente o producto
                    <div className="input-icon">
                      <Search size={16} />
                      <input
                        aria-label="Buscar componente o producto del bus"
                        title={searchHint}
                        value={componentQuery}
                        onChange={(event) =>
                          update({ busQuery: event.target.value, busOffset: null })
                        }
                        placeholder="Descripción o componente…"
                      />
                    </div>
                  </label>
                  <MultiSelectFilter
                    label="Sistema"
                    emptyLabel="Todos"
                    options={[
                      ...new Set(sheet.components.map((item) => item.system || 'Sin sistema')),
                    ]
                      .sort()
                      .map((value) => ({ value, label: value }))}
                    selected={systems}
                    onChange={(value) => update({ busSystem: value, busOffset: null })}
                  />
                  <MultiSelectFilter
                    label="Estado"
                    emptyLabel="Todos"
                    options={Object.keys(sheet.state_counts).map((value) => ({
                      value,
                      label: fichaStateLabel(value),
                    }))}
                    selected={states}
                    onChange={(value) => update({ busState: value, busOffset: null })}
                  />
                  <button
                    className="text-button"
                    onClick={() =>
                      update({
                        busQuery: null,
                        busSystem: null,
                        busState: null,
                        busOffset: null,
                        busAll: null,
                        busFocusedSystem: null,
                      })
                    }
                  >
                    Limpiar
                  </button>
                </FilterToolbar>
                {focusedSystem ? (
                  <button
                    className="text-button fleet-system-back"
                    onClick={() => chooseSystem(null)}
                  >
                    <ArrowLeft size={15} /> Todos los sistemas
                  </button>
                ) : (
                  <div ref={tileStart}>
                    <VehicleSystemTiles groups={groups} onSelect={chooseSystem} />
                  </div>
                )}
                <section
                  className={`ficha-module-results fleet-bus-component-section${attentionOnly ? ' attention-results' : ''}`}
                  aria-label={
                    focusedSystem
                      ? 'Componentes del sistema'
                      : attentionOnly
                        ? 'Componentes por atender'
                        : 'Resultados de componentes'
                  }
                >
                  <header className="fleet-bus-result" ref={start} tabIndex={-1}>
                    {attentionOnly && <FichaAssetIcon name="atencion" />}
                    <div className="fleet-bus-result-title">
                      <h3>
                        {focusedSystem ||
                          (attentionOnly
                            ? 'Por atender en toda la ficha'
                            : 'Resultados de componentes')}
                      </h3>
                      <p>
                        <strong role="status">
                          {number(items.length)} {items.length === 1 ? 'componente' : 'componentes'}
                        </strong>
                      </p>
                    </div>
                    {!focusedSystem && (
                      <label>
                        <input
                          type="checkbox"
                          checked={all}
                          onChange={(event) =>
                            update({
                              busAll: event.target.checked ? '1' : null,
                              busState: null,
                              busOffset: null,
                            })
                          }
                        />{' '}
                        Mostrar todos los componentes
                      </label>
                    )}
                  </header>
                  {!items.slice(offset, offset + size).length ? (
                    <Empty
                      title={
                        offset
                          ? 'Esta página no tiene resultados'
                          : attentionOnly
                            ? 'Sin componentes por atender'
                            : 'No hay componentes con esta selección'
                      }
                    >
                      <button
                        className="text-button"
                        onClick={() =>
                          update({
                            busAll: '1',
                            busQuery: null,
                            busState: null,
                            busSystem: null,
                            busFocusedSystem: null,
                            busOffset: null,
                          })
                        }
                      >
                        Ver todos los componentes
                      </button>
                    </Empty>
                  ) : (
                    <div className="table-scroll">
                      <table className="fleet-bus-components" aria-label="Componentes del bus">
                        <thead>
                          <tr>
                            <th>Componente</th>
                            <th>Estado</th>
                            <th>Recorrido / referencia</th>
                            <th>Vida consumida</th>
                            <th>Restante / exceso</th>
                          </tr>
                        </thead>
                        <tbody>
                          {items.slice(offset, offset + size).map((item) => (
                            <tr
                              key={JSON.stringify([item.component, item.system])}
                              onClick={(event) => openPart(item, event.currentTarget)}
                            >
                              <td>
                                <button
                                  className="fleet-part-open"
                                  aria-label={`Abrir ${item.component} · ${item.system || 'Sin sistema'}`}
                                >
                                  {item.component}
                                </button>
                                <small>{item.system || 'Sin sistema'}</small>
                                <small>
                                  {item.progress.evidence
                                    ? `${date(item.progress.evidence.date)}${item.progress.evidence.work_order ? ' · OT ' + item.progress.evidence.work_order : ''}`
                                    : 'Sin cambio registrado'}
                                </small>
                              </td>
                              <td>
                                <Badge>{fichaStateLabel(item.state)}</Badge>
                                {item.progress.reason && <small>{item.progress.reason}</small>}
                              </td>
                              <td>
                                <strong>{km(item.progress.distance_km)}</strong>
                                {item.progress.frequency_km != null && (
                                  <small>Frecuencia: {km(item.progress.frequency_km)}</small>
                                )}
                              </td>
                              <td>
                                {item.progress.percent == null ? (
                                  <span className="muted">
                                    {item.progress.frequency_km == null
                                      ? 'Sin frecuencia definida'
                                      : 'Sin recorrido calculado'}
                                  </span>
                                ) : (
                                  <strong>{number(item.progress.percent)} %</strong>
                                )}
                              </td>
                              <td>
                                <div className="fleet-bus-balance">
                                  <div>
                                    <strong className={item.progress.over_plan ? 'overdue' : ''}>
                                      {item.progress.remaining_km == null
                                        ? '—'
                                        : km(Math.abs(item.progress.remaining_km))}
                                    </strong>
                                    {item.progress.remaining_km != null && (
                                      <small>
                                        {item.progress.over_plan ? 'de exceso' : 'restantes'}
                                      </small>
                                    )}
                                  </div>
                                  <ChevronRight size={15} />
                                </div>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                  <Pages
                    offset={offset}
                    total={items.length}
                    busy={detail.isFetching}
                    onChange={(value) => page(value)}
                  />
                </section>
              </div>
            )}
          </div>
          <div
            role="tabpanel"
            id="fleet-bus-sections-history-panel"
            aria-labelledby="fleet-bus-sections-history"
            hidden={section !== 'history'}
          >
            <div className="fleet-bus-content">
              <div className="fleet-history-heading">
                <div>
                  <h2>Historial</h2>
                </div>
                <PartsLink
                  className="text-button"
                  href={
                    '/app/mantenimiento/trabajos?' +
                    new URLSearchParams({ padron, vehicleReturn: location })
                  }
                >
                  Gestionar trabajos <ArrowUpRight size={14} />
                </PartsLink>
              </div>
              <div className="fleet-history-toolbar">
                <DetailTabs
                  id="fleet-bus-history"
                  label="Tipo de historial"
                  value={history}
                  options={[
                    { value: 'outputs', label: 'Salidas ERP' },
                    { value: 'interventions', label: 'Trabajos' },
                  ]}
                  onChange={(value) => {
                    update({ busHistory: value, busOutput: null, busWork: null }, false);
                  }}
                />
                {history === 'outputs' && (
                  <div className="fleet-history-search">
                    <div className="input-icon">
                      <Search size={16} />
                      <input
                        aria-label="Buscar en las salidas del bus"
                        maxLength={100}
                        title={searchHint}
                        value={search}
                        onChange={(event) => setSearch(event.target.value)}
                        placeholder="Producto, componente u OT…"
                      />
                    </div>
                  </div>
                )}
              </div>
              <div
                role="tabpanel"
                id={`fleet-bus-history-${history}-panel`}
                aria-labelledby={`fleet-bus-history-${history}`}
                ref={historyStart}
                tabIndex={-1}
              >
                {history === 'outputs' && (
                  <SiteFilter
                    calculation={calculation}
                    selected={params.getAll('site')}
                    onChange={(values) => {
                      const target = new URL(window.location.href);
                      target.searchParams.delete('site');
                      target.searchParams.delete('busOutput');
                      target.searchParams.delete('busHistoryOffset');
                      values.forEach((v) => target.searchParams.append('site', v));
                      navigate(target.pathname + target.search, false);
                    }}
                  />
                )}
                {history === 'outputs' && !calculation ? (
                  <Empty title="No hay una publicación para consultar salidas" />
                ) : query.error ? (
                  <ErrorBox error={query.error} retry={() => void query.refetch()} />
                ) : query.isPending ? (
                  <Empty title="Consultando historial…" />
                ) : !(history === 'outputs'
                    ? outputs.data?.items.length
                    : works.data?.items.length) ? (
                  <Empty title="No hay registros con esta selección">
                    {historyOffset > 0 && (
                      <button className="text-button" onClick={() => page(0, true)}>
                        Volver a la primera página
                      </button>
                    )}
                  </Empty>
                ) : (
                  <div className="table-scroll">
                    <table
                      className={`fleet-history-table ${history === 'outputs' ? 'fleet-output-table' : ''}`}
                      aria-label="Historial del bus"
                      aria-busy={query.isFetching}
                    >
                      <thead>
                        <tr>
                          <th scope="col">{history === 'outputs' ? 'Fecha / OT' : 'Fecha'}</th>
                          <th scope="col">{history === 'outputs' ? 'Producto' : 'Trabajo'}</th>
                          <th scope="col">
                            {history === 'outputs' ? 'Cantidad' : 'Vida asignada'}
                          </th>
                          {history === 'interventions' && <th scope="col">Estado</th>}
                        </tr>
                      </thead>
                      <tbody>
                        {history === 'outputs'
                          ? outputs.data?.items.map((row) => (
                              <tr
                                key={row.id}
                                onClick={(event) => {
                                  if (query.isFetching || query.isPlaceholderData) return;
                                  event.currentTarget
                                    .querySelector('button')
                                    ?.focus({ preventScroll: true });
                                  update({ busOutput: String(row.id), busWork: null }, false);
                                }}
                              >
                                <td>
                                  {date(row.date)}
                                  <small>
                                    {row.work_order ? 'OT ' + row.work_order : 'Sin OT'}
                                  </small>
                                  <SiteLabels sites={row.sites} />
                                </td>
                                <td>
                                  <button
                                    className="fleet-part-open"
                                    aria-label={row.description || 'Descripción no disponible'}
                                    disabled={query.isFetching || query.isPlaceholderData}
                                  >
                                    {row.description.split('|')[0].trim() ||
                                      'Descripción no disponible'}
                                    {row.description.includes('|') && (
                                      <small>
                                        {row.description
                                          .split('|')
                                          .slice(1)
                                          .map((part) => part.trim())
                                          .filter(Boolean)
                                          .join(' · ')}
                                      </small>
                                    )}
                                  </button>
                                </td>
                                <td>
                                  <div className="fleet-output-quantity">
                                    <span>
                                      {quantity.format(row.quantity)} {row.unit || 'Sin unidad'}
                                    </span>
                                    <ChevronRight size={17} aria-hidden="true" />
                                  </div>
                                </td>
                              </tr>
                            ))
                          : works.data?.items.map((row) => (
                              <tr
                                key={row.id}
                                onClick={(event) => {
                                  if (query.isFetching || query.isPlaceholderData) return;
                                  event.currentTarget
                                    .querySelector('button')
                                    ?.focus({ preventScroll: true });
                                  update({ busWork: row.id, busOutput: null }, false);
                                }}
                              >
                                <td>
                                  {date(row.performed_on)}
                                  <small>{row.campaign_name || 'Trabajo individual'}</small>
                                </td>
                                <td>
                                  <button
                                    className="fleet-part-open"
                                    disabled={query.isFetching || query.isPlaceholderData}
                                  >
                                    {row.component}
                                  </button>
                                  <small>
                                    {row.condition === 'repair'
                                      ? 'Reparación'
                                      : 'Reemplazo externo'}{' '}
                                    · Cantidad: {number(row.quantity ?? 1)}
                                  </small>
                                </td>
                                <td>{km(row.life_km)}</td>
                                <td>
                                  <Badge>{row.is_active ? 'Vigente' : 'Anulada'}</Badge>
                                </td>
                              </tr>
                            ))}
                      </tbody>
                    </table>
                  </div>
                )}
                {(history === 'interventions' || calculation) && (
                  <Pages
                    offset={historyOffset}
                    total={history === 'outputs' ? (outputs.data?.total ?? 0) : undefined}
                    more={works.data?.has_more}
                    busy={query.isFetching || query.isPlaceholderData}
                    onChange={(value) => page(value, true)}
                  />
                )}
              </div>
              <PartsLink
                className="text-button fleet-maintenance-link"
                href={
                  '/app/mantenimiento/programacion?' +
                  new URLSearchParams({ vehicle: padron, vehicleReturn: location })
                }
              >
                Consultar mantenimiento del bus <ArrowUpRight size={14} />
              </PartsLink>
            </div>
          </div>
        </>
      )}
      <div
        role="tabpanel"
        id="fleet-bus-sections-technical-panel"
        aria-labelledby="fleet-bus-sections-technical"
        hidden={section !== 'technical'}
      >
        {(technicalVisited || section === 'technical') && <VehicleTechnicalPanel padron={padron} />}
      </div>
      {selected && data && (
        <ComponentSheetDetail
          readOnly
          padron={padron}
          item={selected}
          calculationId={data.calculation_id}
          codeDescriptions={data.code_descriptions}
          onClose={() => update({ busPiece: null, busPieceSystem: null })}
          actions={
            <div className="parts-evidence-actions">
              <button className="button primary" onClick={() => setWorkComponent(selected)}>
                <Plus size={16} aria-hidden="true" /> Registrar trabajo
              </button>
              <button
                className="button secondary"
                onClick={() =>
                  update({ vehicleSection: 'history', busPiece: null, busPieceSystem: null }, false)
                }
              >
                Historial del bus
              </button>
              <PartsLink className="text-button" href={catalogLink(selected)}>
                Configurar componente <ArrowUpRight size={14} />
              </PartsLink>
            </div>
          }
        />
      )}
      {workComponent && (
        <InterventionForm
          workPresentation
          initial={{ padron, component: workComponent.component, system: workComponent.system }}
          onClose={() => setWorkComponent(null)}
        />
      )}
      {record && (
        <Modal
          open
          title={'description' in record ? record.description || 'Salida ERP' : record.component}
          description={`Padrón ${padron} · ${'description' in record ? 'Salida publicada' : 'Intervención actual'}`}
          onClose={() => update({ busOutput: null, busWork: null })}
        >
          <div className="fleet-record-evidence">
            <dl className="facts">
              <div>
                <dt>Fecha</dt>
                <dd>{date('date' in record ? record.date : record.performed_on)}</dd>
              </div>
              <div>
                <dt>Kilometraje al registro</dt>
                <dd>{km(record.odometer_km)}</dd>
              </div>
              <div>
                <dt>Cantidad</dt>
                <dd>
                  {quantity.format(record.quantity)}{' '}
                  {'unit' in record ? record.unit || 'Sin unidad' : 'piezas'}
                </dd>
              </div>
              {'work_order' in record ? (
                <>
                  <div>
                    <dt>OT</dt>
                    <dd>{record.work_order || 'Sin OT'}</dd>
                  </div>
                  <div>
                    <dt>Código ERP</dt>
                    <dd>{record.code}</dd>
                  </div>
                  <div>
                    <dt>Componente</dt>
                    <dd>{record.component || 'Sin componente'}</dd>
                  </div>
                  <div>
                    <dt>Sistema</dt>
                    <dd>{record.system || 'Sin sistema'}</dd>
                  </div>
                </>
              ) : (
                <>
                  <div>
                    <dt>Vida asignada</dt>
                    <dd>{km(record.life_km)}</dd>
                  </div>
                  <div>
                    <dt>Estado</dt>
                    <dd>{record.is_active ? 'Vigente' : 'Anulada'}</dd>
                  </div>
                  <div>
                    <dt>Observación</dt>
                    <dd>{record.notes || 'Sin observación'}</dd>
                  </div>
                </>
              )}
            </dl>
            {!('description' in record) && (
              <PartsLink
                className="text-button"
                href={`/app/mantenimiento/trabajos?work=${encodeURIComponent(record.id)}&vehicleReturn=${encodeURIComponent(location)}`}
              >
                Abrir trabajo <ArrowUpRight size={16} />
              </PartsLink>
            )}
            {!('description' in record) && record.campaign_id && (
              <PartsLink
                className="text-button"
                href={`/app/mantenimiento/campanas?campaign=${encodeURIComponent(record.campaign_id)}&vehicleReturn=${encodeURIComponent(location)}`}
              >
                Abrir campaña <ArrowUpRight size={16} />
              </PartsLink>
            )}
          </div>
        </Modal>
      )}
    </section>
  );
}
