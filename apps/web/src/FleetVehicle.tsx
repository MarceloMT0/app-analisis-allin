import { useEffect, useMemo, useRef, useState, type RefObject } from 'react';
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
import {
  appApi,
  date,
  number,
  type FichaDetail,
  type VehicleSheetComponent,
  type VehicleComponentSheet,
} from './api';
import { navigate, useLocation, useViewActive } from './navigation';
import { searchHint } from './textSearch';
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
import {
  componentSystem,
  displayedVehicleComponents,
  filterVehicleComponents,
  summarizeVehicleSystems,
} from './fleetVehicleComponents';
import './styles/fleet-vehicle.css';

type UpdateFields = Record<string, string | string[] | null>;
type SheetComponent = VehicleSheetComponent;
const sections = [
  { value: 'summary', label: 'Resumen' },
  { value: 'history', label: 'Historial' },
  { value: 'technical', label: 'Datos técnicos' },
];
const clearPiece = { busPiece: null, busPieceSystem: null };
const clearEvidence = { ...clearPiece, busOutput: null, busWork: null };
const clearFilters = {
  busQuery: null,
  busSystem: null,
  busState: null,
  busOffset: null,
  busAll: null,
  busFocusedSystem: null,
};

function currentSection(raw: string | null) {
  return raw === 'technical' || raw === 'history' ? raw : 'summary';
}

function readVehicleLocation(location: string) {
  const params = new URL(location, window.location.origin).searchParams;
  return {
    section: currentSection(params.get('vehicleSection')),
    calculation: params.get('vehicleCalculation') || '',
    query: params.get('busQuery') || '',
    systems: params.getAll('busSystem'),
    states: params.getAll('busState'),
    all: params.get('busAll') === '1',
    offset: offsetOf(params.get('busOffset')),
    focusedSystem: params.get('busFocusedSystem') || '',
    piece: params.get('busPiece'),
    pieceSystem: params.get('busPieceSystem') || '',
    location,
  };
}

type VehicleLocation = ReturnType<typeof readVehicleLocation>;

function appendVehicleQuery(params: URLSearchParams, key: string, value: UpdateFields[string]) {
  params.delete(key);
  if (value == null) return;
  const values = Array.isArray(value) ? value : [value];
  for (const entry of values) if (entry !== '') params.append(key, entry);
}

function updateVehicleLocation(patch: UpdateFields, replace = true) {
  const target = new URL(window.location.href);
  for (const [key, value] of Object.entries(patch))
    appendVehicleQuery(target.searchParams, key, value);
  // Local panels stay mounted, including an in-progress technical correction.
  navigate(target.pathname + target.search, false, replace, true);
}

function useVehicleRecord(padron: string, calculation: string) {
  return useQuery({
    queryKey: ['fleet-vehicle', padron, calculation],
    staleTime: Infinity,
    queryFn: ({ signal }) =>
      appApi<FichaDetail>(
        `/ficha/padrones/${encodeURIComponent(padron)}?${new URLSearchParams(calculation ? { calculation_id: calculation } : {})}`,
        { signal },
      ),
  });
}

function saveLastVehicle(padron: string) {
  try {
    sessionStorage.setItem('allin.ficha.last-padron', padron);
  } catch {
    /* Optional storage. */
  }
}

function usePinVehicle(padron: string, calculation: string, data?: FichaDetail) {
  const client = useQueryClient();
  const published = data?.calculation_id;
  useEffect(() => {
    if (!calculation && published) {
      client.setQueryData(['fleet-vehicle', padron, published], data);
      updateVehicleLocation({ vehicleCalculation: published });
    }
    if (data) saveLastVehicle(padron);
  }, [calculation, published, padron, client]);
}

type VehicleRecord = ReturnType<typeof useVehicleRecord>;

function latestVehicleCalculation(status: ReturnType<typeof usePublicationState>['data']) {
  return status?.publications?.preventive_status?.calculation_id;
}

function useRefreshVehicle(padron: string, calculation: string, detail: VehicleRecord) {
  const active = useViewActive();
  const client = useQueryClient();
  const publication = usePublicationState();
  const [refreshing, setRefreshing] = useState(false);
  async function refresh() {
    setRefreshing(true);
    try {
      const status = await publication.refetch();
      const id = latestVehicleCalculation(status.data);
      if (!active.current) return;
      if (id && id !== calculation) {
        updateVehicleLocation({
          vehicleCalculation: id,
          busOffset: null,
          busHistoryOffset: null,
          ...clearPiece,
        });
      } else await detail.refetch();
      await client.invalidateQueries({ queryKey: ['fleet-vehicle-history', padron] });
      if (!hasDrafts()) await client.invalidateQueries({ queryKey: ['technical-profile', padron] });
    } finally {
      setRefreshing(false);
    }
  }
  return { refreshing, refresh, latest: latestVehicleCalculation(publication.data) };
}

type Refresh = ReturnType<typeof useRefreshVehicle>;

function VehicleToolbar({
  onBack,
  refresh,
  busy,
}: {
  onBack: () => void;
  refresh: Refresh;
  busy: boolean;
}) {
  return (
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
        disabled={refresh.refreshing || busy}
        onClick={() => void refresh.refresh()}
      >
        <RefreshCw size={15} /> Actualizar datos
      </button>
    </div>
  );
}

function closeVehicleSwitch(details: HTMLDetailsElement, focusSummary: boolean) {
  details.open = false;
  if (focusSummary) details.querySelector('summary')?.focus();
}

function VehicleSwitch({ padron }: { padron: string }) {
  const [nextPadron, setNextPadron] = useState(padron);
  return (
    <details
      className="fleet-padron-switch"
      onKeyDown={(event) => {
        if (event.key !== 'Escape') return;
        event.stopPropagation();
        closeVehicleSwitch(event.currentTarget, true);
      }}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget))
          closeVehicleSwitch(event.currentTarget, false);
      }}
    >
      <summary>
        Cambiar padrón <ChevronDown size={14} aria-hidden="true" />
      </summary>
      <form
        data-navigation-form
        onSubmit={(event) => {
          event.preventDefault();
          const target = nextPadron.trim();
          if (target) navigate('/app/flota/vehiculos/' + encodeURIComponent(target), false);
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
  );
}

function VehicleMetadata({ vehicle }: { vehicle: FichaDetail['vehicle'] }) {
  const extra = [vehicle.brand, vehicle.manufacture_year, vehicle.fuel].filter(Boolean).join(' · ');
  return (
    <>
      <p>
        {vehicle.plate || 'Sin placa'} · {vehicle.family || 'Sin familia'}
      </p>
      <p>{extra || 'Sin datos adicionales'}</p>
      <div className="fleet-bus-badges">
        <Badge>{vehicle.operational_status}</Badge>
        <Badge>{vehicle.preventive_state}</Badge>
      </div>
    </>
  );
}

function maintenanceDistance(vehicle: FichaDetail['vehicle']) {
  if (vehicle.overdue_special) {
    const distance = vehicle.overdue_special.distance_since_last_mp_km;
    return distance == null
      ? 'Sin kilometraje del último MP'
      : `${km(distance)} desde el último MP`;
  }
  return vehicle.remaining_km == null
    ? 'Sin kilometraje de referencia'
    : `${km(vehicle.remaining_km)} restantes`;
}

function VehicleSummary({ data }: { data: FichaDetail }) {
  const { vehicle, component_sheet: sheet } = data;
  return (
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
        <strong>{vehicle.next_maintenance_type || '—'}</strong>
        <small>{maintenanceDistance(vehicle)}</small>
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
          updateVehicleLocation(
            { vehicleSection: 'summary', ...clearFilters, ...clearPiece },
            false,
          )
        }
      >
        <span>
          <FichaAssetIcon name="atencion" /> Por atender
        </span>
        <strong>{number(vehicle.component_attention_count)}</strong>
        <small>Vencidos, próximos o por revisar</small>
      </button>
      <div>
        <span>
          <FichaAssetIcon name="fecha" /> Datos al
        </span>
        <strong className="fleet-bus-cutoff">{date(sheet?.cutoff_date)}</strong>
      </div>
    </div>
  );
}

function VehicleCover({ data, padron }: { data?: FichaDetail; padron: string }) {
  return (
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
            <VehicleSwitch padron={padron} />
          </div>
          {data && <VehicleMetadata vehicle={data.vehicle} />}
        </div>
      </header>
      {data && <VehicleSummary data={data} />}
    </div>
  );
}

function VehicleComponentFilters({
  filters,
  sheet,
}: {
  filters: VehicleLocation;
  sheet: VehicleComponentSheet;
}) {
  const systems = useMemo(
    () =>
      [...new Set(sheet.components.map((item) => componentSystem(item.system)))]
        .sort()
        .map((value) => ({ value, label: value })),
    [sheet.components],
  );
  const states = useMemo(
    () =>
      Object.keys(sheet.state_counts).map((value) => ({
        value,
        label: fichaStateLabel(value),
      })),
    [sheet.state_counts],
  );
  return (
    <FilterToolbar className="fleet-bus-filters">
      <label>
        Buscar componente o producto
        <div className="input-icon">
          <Search size={16} />
          <input
            aria-label="Buscar componente o producto del bus"
            title={searchHint}
            value={filters.query}
            placeholder="Descripción o componente…"
            onChange={(event) =>
              updateVehicleLocation({ busQuery: event.target.value, busOffset: null })
            }
          />
        </div>
      </label>
      <MultiSelectFilter
        label="Sistema"
        emptyLabel="Todos"
        options={systems}
        selected={filters.systems}
        onChange={(value) => updateVehicleLocation({ busSystem: value, busOffset: null })}
      />
      <MultiSelectFilter
        label="Estado"
        emptyLabel="Todos"
        options={states}
        selected={filters.states}
        onChange={(value) => updateVehicleLocation({ busState: value, busOffset: null })}
      />
      <button className="text-button" onClick={() => updateVehicleLocation(clearFilters)}>
        Limpiar
      </button>
    </FilterToolbar>
  );
}

function useVehicleComponentInventory(
  sheet: VehicleComponentSheet,
  filters: VehicleLocation,
  descriptions?: Record<string, string>,
) {
  const { query, systems, states, all, focusedSystem } = filters;
  const filtered = useMemo(
    () => filterVehicleComponents(sheet.components, query, systems, states, descriptions),
    [sheet.components, query, systems.join('\0'), states.join('\0'), descriptions],
  );
  const groups = useMemo(() => summarizeVehicleSystems(filtered), [filtered]);
  const filtersActive = Boolean(all || query.trim() || systems.length || states.length);
  const attentionOnly = !focusedSystem && !filtersActive;
  const items = displayedVehicleComponents(filtered, focusedSystem, filtersActive);
  return { groups, items, attentionOnly };
}

function useVehicleComponentFocus() {
  const start = useRef<HTMLElement>(null);
  const tileStart = useRef<HTMLDivElement>(null);
  function choose(name: string | null) {
    updateVehicleLocation({ busFocusedSystem: name, busOffset: null, ...clearPiece }, false);
    requestAnimationFrame(() => {
      const target = name ? start.current : tileStart.current;
      target?.scrollIntoView({ block: 'nearest' });
      if (name) target?.focus({ preventScroll: true });
      else tileStart.current?.querySelector('button')?.focus({ preventScroll: true });
    });
  }
  function page(offset: number) {
    updateVehicleLocation({ busOffset: String(offset), ...clearEvidence });
    requestAnimationFrame(() => {
      start.current?.scrollIntoView({ block: 'start' });
      start.current?.focus({ preventScroll: true });
    });
  }
  return { start, tileStart, choose, page };
}

function VehicleComponentTiles({
  focus,
  system,
  groups,
}: {
  focus: ReturnType<typeof useVehicleComponentFocus>;
  system: string;
  groups: ReturnType<typeof summarizeVehicleSystems<SheetComponent>>;
}) {
  if (system)
    return (
      <button className="text-button fleet-system-back" onClick={() => focus.choose(null)}>
        <ArrowLeft size={15} /> Todos los sistemas
      </button>
    );
  return (
    <div ref={focus.tileStart}>
      <VehicleSystemTiles groups={groups} onSelect={focus.choose} />
    </div>
  );
}

function VehicleResultsHeader({
  filters,
  attentionOnly,
  count,
  start,
}: {
  filters: VehicleLocation;
  attentionOnly: boolean;
  count: number;
  start: RefObject<HTMLElement | null>;
}) {
  const title =
    filters.focusedSystem ||
    (attentionOnly ? 'Por atender en toda la ficha' : 'Resultados de componentes');
  return (
    <header className="fleet-bus-result" ref={start} tabIndex={-1}>
      {attentionOnly && <FichaAssetIcon name="atencion" />}
      <div className="fleet-bus-result-title">
        <h3>{title}</h3>
        <p>
          <strong role="status">
            {number(count)} {count === 1 ? 'componente' : 'componentes'}
          </strong>
        </p>
      </div>
      {!filters.focusedSystem && (
        <label>
          <input
            type="checkbox"
            checked={filters.all}
            onChange={(event) =>
              updateVehicleLocation({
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
  );
}

function openPart(item: SheetComponent, row: HTMLTableRowElement) {
  row.querySelector<HTMLButtonElement>('.fleet-part-open')?.focus({ preventScroll: true });
  updateVehicleLocation({ busPiece: item.component, busPieceSystem: item.system }, false);
}

function PartName({ item }: { item: SheetComponent }) {
  const system = componentSystem(item.system);
  const evidence = item.progress.evidence;
  const workOrder = evidence?.work_order ? ' · OT ' + evidence.work_order : '';
  return (
    <td>
      <button className="fleet-part-open" aria-label={`Abrir ${item.component} · ${system}`}>
        {item.component}
      </button>
      <small>{system}</small>
      <small>{evidence ? `${date(evidence.date)}${workOrder}` : 'Sin cambio registrado'}</small>
    </td>
  );
}

function PartLife({ progress }: { progress: SheetComponent['progress'] }) {
  if (progress.percent != null) return <strong>{number(progress.percent)} %</strong>;
  return (
    <span className="muted">
      {progress.frequency_km == null ? 'Sin frecuencia definida' : 'Sin recorrido calculado'}
    </span>
  );
}

function PartBalance({ progress }: { progress: SheetComponent['progress'] }) {
  const remainder = progress.remaining_km;
  return (
    <div className="fleet-bus-balance">
      <div>
        <strong className={progress.over_plan ? 'overdue' : ''}>
          {remainder == null ? '—' : km(Math.abs(remainder))}
        </strong>
        {remainder != null && <small>{progress.over_plan ? 'de exceso' : 'restantes'}</small>}
      </div>
      <ChevronRight size={15} />
    </div>
  );
}

function VehiclePartRow({ item }: { item: SheetComponent }) {
  const progress = item.progress;
  return (
    <tr onClick={(event) => openPart(item, event.currentTarget)}>
      <PartName item={item} />
      <td>
        <Badge>{fichaStateLabel(item.state)}</Badge>
        {progress.reason && <small>{progress.reason}</small>}
      </td>
      <td>
        <strong>{km(progress.distance_km)}</strong>
        {progress.frequency_km != null && <small>Frecuencia: {km(progress.frequency_km)}</small>}
      </td>
      <td>
        <PartLife progress={progress} />
      </td>
      <td>
        <PartBalance progress={progress} />
      </td>
    </tr>
  );
}

function VehiclePartsTable({ items }: { items: SheetComponent[] }) {
  return (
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
          {items.map((item) => (
            <VehiclePartRow key={JSON.stringify([item.component, item.system])} item={item} />
          ))}
        </tbody>
      </table>
    </div>
  );
}

function VehiclePartsPage({
  all,
  offset,
  emptyTitle,
}: {
  all: SheetComponent[];
  offset: number;
  emptyTitle: string;
}) {
  const page = all.slice(offset, offset + size);
  if (page.length) return <VehiclePartsTable items={page} />;
  return (
    <Empty title={emptyTitle}>
      <button
        className="text-button"
        onClick={() => updateVehicleLocation({ ...clearFilters, busAll: '1' })}
      >
        Ver todos los componentes
      </button>
    </Empty>
  );
}

const attentionLabels = {
  section: 'Componentes por atender',
  empty: 'Sin componentes por atender',
};
const selectionLabels = {
  section: 'Resultados de componentes',
  empty: 'No hay componentes con esta selección',
};

function componentResultLabels({ focusedSystem, offset }: VehicleLocation, attentionOnly: boolean) {
  const labels = attentionOnly ? attentionLabels : selectionLabels;
  return {
    section: focusedSystem ? 'Componentes del sistema' : labels.section,
    empty: offset ? 'Esta página no tiene resultados' : labels.empty,
  };
}

function VehicleOverview({
  filters,
  sheet,
  descriptions,
  busy,
}: {
  filters: VehicleLocation;
  sheet: VehicleComponentSheet;
  descriptions?: Record<string, string>;
  busy: boolean;
}) {
  const { groups, items, attentionOnly } = useVehicleComponentInventory(
    sheet,
    filters,
    descriptions,
  );
  const focus = useVehicleComponentFocus();
  const labels = componentResultLabels(filters, attentionOnly);
  return (
    <div className="fleet-bus-content fleet-bus-overview">
      <VehicleComponentFilters filters={filters} sheet={sheet} />
      <VehicleComponentTiles focus={focus} system={filters.focusedSystem} groups={groups} />
      <section
        className={`ficha-module-results fleet-bus-component-section${attentionOnly ? ' attention-results' : ''}`}
        aria-label={labels.section}
      >
        <VehicleResultsHeader
          filters={filters}
          attentionOnly={attentionOnly}
          count={items.length}
          start={focus.start}
        />
        <VehiclePartsPage all={items} offset={filters.offset} emptyTitle={labels.empty} />
        <FleetVehiclePages
          offset={filters.offset}
          total={items.length}
          busy={busy}
          onChange={focus.page}
        />
      </section>
    </div>
  );
}

function PublicationNotice({ calculation, refresh }: { calculation: string; refresh: Refresh }) {
  if (!calculation || !refresh.latest || refresh.latest === calculation) return null;
  return (
    <div className="notice fleet-bus-new">
      <span>Hay nuevos resultados publicados.</span>
      <button
        className="text-button"
        disabled={refresh.refreshing}
        onClick={() => void refresh.refresh()}
      >
        Actualizar resultados
      </button>
    </div>
  );
}

function VehicleSummaryPanel({
  filters,
  detail,
  onTab,
}: {
  filters: VehicleLocation;
  detail: VehicleRecord;
  onTab: (value: string) => void;
}) {
  const data = detail.data;
  if (!data) return null;
  const sheet = data.component_sheet;
  return (
    <>
      <DetailTabs
        id="fleet-bus-sections"
        label="Secciones de la ficha"
        value={filters.section}
        options={sections}
        onChange={onTab}
      />
      <div
        role="tabpanel"
        id="fleet-bus-sections-summary-panel"
        aria-labelledby="fleet-bus-sections-summary"
        hidden={filters.section !== 'summary'}
      >
        {sheet ? (
          <VehicleOverview
            filters={filters}
            sheet={sheet}
            descriptions={data.code_descriptions}
            busy={detail.isFetching}
          />
        ) : (
          <Empty title="Aún no hay componentes calculados para este bus" />
        )}
      </div>
    </>
  );
}

function useVehicleTabs(section: VehicleLocation['section']) {
  const [visited, setVisited] = useState(section === 'technical');
  useEffect(() => {
    if (section === 'technical') setVisited(true);
  }, [section]);
  function onTab(value: string) {
    if (value === 'technical') setVisited(true);
    updateVehicleLocation({ vehicleSection: value, ...clearEvidence }, false);
  }
  return { visited, onTab };
}

function VehicleTechnicalTab({
  padron,
  isCurrent,
  visited,
}: {
  padron: string;
  isCurrent: boolean;
  visited: boolean;
}) {
  return (
    <div
      role="tabpanel"
      id="fleet-bus-sections-technical-panel"
      aria-labelledby="fleet-bus-sections-technical"
      hidden={!isCurrent}
    >
      {(visited || isCurrent) && <VehicleTechnicalPanel padron={padron} />}
    </div>
  );
}

function catalogLink(item: SheetComponent, location: string) {
  return (
    '/app/catalogo/componentes/detalle?' +
    new URLSearchParams({
      entity_component: item.component,
      entity_system: item.system,
      vehicleReturn: location,
      section: 'frecuencias',
    })
  );
}

function VehiclePartEvidence({
  data,
  filters,
  padron,
  register,
}: {
  data?: FichaDetail;
  filters: VehicleLocation;
  padron: string;
  register: (item: SheetComponent) => void;
}) {
  const selected = data?.component_sheet?.components.find(
    (item) => item.component === filters.piece && item.system === filters.pieceSystem,
  );
  if (!selected || !data) return null;
  return (
    <ComponentSheetDetail
      readOnly
      padron={padron}
      item={selected}
      calculationId={data.calculation_id}
      codeDescriptions={data.code_descriptions}
      onClose={() => updateVehicleLocation(clearPiece)}
      actions={
        <div className="parts-evidence-actions">
          <button className="button primary" onClick={() => register(selected)}>
            <Plus size={16} aria-hidden="true" /> Registrar trabajo
          </button>
          <button
            className="button secondary"
            onClick={() =>
              updateVehicleLocation({ vehicleSection: 'history', ...clearPiece }, false)
            }
          >
            Historial del bus
          </button>
          <PartsLink className="text-button" href={catalogLink(selected, filters.location)}>
            Configurar componente <ArrowUpRight size={14} />
          </PartsLink>
        </div>
      }
    />
  );
}

function VehicleLoading({ detail }: { detail: VehicleRecord }) {
  if (detail.error) return <ErrorBox error={detail.error} retry={() => void detail.refetch()} />;
  return detail.isPending ? <Empty title="Cargando ficha del bus…" /> : null;
}

export default function FleetVehicle({ padron, onBack }: { padron: string; onBack: () => void }) {
  const location = useLocation();
  const filters = useMemo(() => readVehicleLocation(location), [location]);
  const detail = useVehicleRecord(padron, filters.calculation);
  usePinVehicle(padron, filters.calculation, detail.data);
  const refresh = useRefreshVehicle(padron, filters.calculation, detail);
  const tabs = useVehicleTabs(filters.section);
  const [work, setWork] = useState<SheetComponent | null>(null);
  return (
    <section className="fleet-vehicle" aria-label={`Ficha del padrón ${padron}`}>
      <VehicleToolbar onBack={onBack} refresh={refresh} busy={detail.isFetching} />
      <VehicleCover data={detail.data} padron={padron} />
      <VehicleLoading detail={detail} />
      {detail.data && <PublicationNotice calculation={filters.calculation} refresh={refresh} />}
      <VehicleSummaryPanel filters={filters} detail={detail} onTab={tabs.onTab} />
      <FleetVehicleHistory
        padron={padron}
        location={location}
        calculation={filters.calculation}
        ready={Boolean(detail.data)}
        visible={filters.section === 'history'}
        update={updateVehicleLocation}
      />
      <VehicleTechnicalTab
        padron={padron}
        isCurrent={filters.section === 'technical'}
        visited={tabs.visited}
      />
      <VehiclePartEvidence
        data={detail.data}
        filters={filters}
        padron={padron}
        register={setWork}
      />
      {work && (
        <InterventionForm
          workPresentation
          initial={{ padron, component: work.component, system: work.system }}
          onClose={() => setWork(null)}
        />
      )}
    </section>
  );
}
