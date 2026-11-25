import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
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
import { navigate, useLocation, useViewActive } from './navigation';
import { textSearch, searchHint } from './textSearch';
import { fichaStateLabel } from './fichaLabels';
import { Badge, DetailTabs, Empty, ErrorBox } from './ui';
import { FilterToolbar } from './FilterToolbar';
import { MultiSelectFilter } from './MultiSelectFilter';
import { ComponentSheetDetail } from './ComponentEvidence';
import { VehicleTechnicalPanel } from './TechnicalCompatibility';
import { VehicleSystemTiles, FichaAssetIcon } from './VehicleModules';
import { PartsLink } from './FleetPartsNavigation';
import { usePublicationState } from './publicationState';
import { hasDrafts } from './navigationBlocker';
import { InterventionForm } from './Interventions';
import {
  FleetVehicleHistory,
  FleetVehiclePages,
  fleetVehicleOffset as offsetOf,
  fleetVehiclePageSize as size,
  formatFleetKilometers as km,
} from './FleetVehicleHistory';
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
export default function FleetVehicle({ padron, onBack }: { padron: string; onBack: () => void }) {
  const active = useViewActive();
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
  const start = useRef<HTMLElement>(null);
  const tileStart = useRef<HTMLDivElement>(null);
  const update = useCallback((patch: Record<string, string | string[] | null>, replace = true) => {
    const target = new URL(window.location.href);
    for (const [key, value] of Object.entries(patch)) {
      target.searchParams.delete(key);
      if (value != null)
        for (const entry of Array.isArray(value) ? value : [value])
          if (entry !== '') target.searchParams.append(key, entry);
    }
    // Local panels stay mounted, including an in-progress technical correction.
    navigate(target.pathname + target.search, false, replace, true);
  }, []);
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
  const latest = publication.data?.publications?.preventive_status?.calculation_id;
  const [refreshing, setRefreshing] = useState(false);
  async function refresh() {
    setRefreshing(true);
    try {
      const status = await publication.refetch(),
        id = status.data?.publications?.preventive_status?.calculation_id;
      if (!active.current) return;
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
  function openPart(item: VehicleSheetComponent, row?: HTMLTableRowElement) {
    row?.querySelector<HTMLButtonElement>('.fleet-part-open')?.focus({ preventScroll: true });
    update({ busPiece: item.component, busPieceSystem: item.system }, false);
  }
  function page(value: number) {
    update({
      busOffset: String(value),
      busPiece: null,
      busPieceSystem: null,
      busOutput: null,
      busWork: null,
    });
    requestAnimationFrame(() => {
      const target = start.current;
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
                  <FleetVehiclePages
                    offset={offset}
                    total={items.length}
                    busy={detail.isFetching}
                    onChange={(value) => page(value)}
                  />
                </section>
              </div>
            )}
          </div>
        </>
      )}
      <FleetVehicleHistory
        padron={padron}
        location={location}
        calculation={calculation}
        ready={Boolean(data)}
        visible={section === 'history'}
        update={update}
      />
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
    </section>
  );
}
