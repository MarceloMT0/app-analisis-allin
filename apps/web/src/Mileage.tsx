import { kilometers } from './distanceFormat';
import { useEffect, useState } from 'react';
import { useQuery, type UseQueryResult } from '@tanstack/react-query';
import { ArrowUpRight, ChevronRight, Gauge, RefreshCw, Search } from 'lucide-react';
import { appApi, date, number } from './api';
import { PartsLink } from './FleetPartsNavigation';
import { MultiSelectFilter } from './MultiSelectFilter';
import { navigate, useLocation, useViewActive } from './navigation';
import { usePublicationState } from './publicationState';
import { queryParams } from './queryFilters';
import { searchHint } from './textSearch';
import { Empty, ErrorBox, Modal } from './ui';
import './styles/data-outputs.css';
import './styles/mileage.css';

const observations = {
  current: 'Sin observaciones',
  behind: 'Lectura anterior',
  negative: 'Recorrido negativo',
  missing: 'Sin lecturas',
};
const endpoint = '/analisis/kilometraje';
const pageSize = 25;
const historySize = 10;
const uuid = /^[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}$/i;

interface MileageVehicle {
  padron: string;
  family: string | null;
  reading_date: string | null;
  accumulated_km: number | null;
  distance_km: number | null;
  observation: keyof typeof observations;
}

interface PageInfo {
  total: number;
  offset: number;
  limit: number;
}

interface MileagePage extends PageInfo {
  calculation_id: string;
  latest_reading_date: string | null;
  items: MileageVehicle[];
  families: string[];
}

interface MileageHistory extends PageInfo {
  family: string | null;
  latest_reading_date: string | null;
  accumulated_km: number | null;
  batch_key: string;
  source_file: string;
  source_table: string;
  items: {
    reading_date: string;
    accumulated_km: number;
    distance_km: number;
    source_rows: { row_number: number; distance_km: number }[];
  }[];
}

function pageOffset(value: string | null, limit: number) {
  const offset = Number(value);
  return Number.isSafeInteger(offset) && offset >= 0 ? Math.floor(offset / limit) * limit : 0;
}

function Pages({
  total,
  offset,
  limit,
  label,
  onChange,
}: PageInfo & {
  label: string;
  onChange: (offset: number) => void;
}) {
  if (total <= limit && !offset) return null;
  const beyond = offset >= total && offset > 0;
  return (
    <nav className="data-output-pages" aria-label={label}>
      <span>
        {beyond
          ? `${number(total)} resultados`
          : `${number(offset + 1)}–${number(Math.min(offset + limit, total))} de ${number(total)}`}
      </span>
      <div>
        {beyond ? (
          <button className="button secondary" onClick={() => onChange(0)}>
            Primera página
          </button>
        ) : (
          <>
            <button
              className="button secondary"
              disabled={offset === 0}
              onClick={() => onChange(offset - limit)}
            >
              Anterior
            </button>
            <button
              className="button secondary"
              disabled={offset + limit >= total}
              onClick={() => onChange(offset + limit)}
            >
              Siguiente
            </button>
          </>
        )}
      </div>
    </nav>
  );
}

function Distance({ value }: { value: number | null }) {
  if (value == null) return <>—</>;
  return (
    <span className={value < 0 ? 'mileage-negative' : undefined}>{kilometers(value, true)} km</span>
  );
}

function HistorySummary({ data }: { data: MileageHistory }) {
  return (
    <div className="data-output-summary">
      <dl className="data-output-hero">
        <dt>Kilometraje acumulado</dt>
        <dd>
          {data.accumulated_km == null ? (
            '—'
          ) : (
            <>
              {kilometers(data.accumulated_km)} <small>km</small>
            </>
          )}
        </dd>
      </dl>
      <dl className="data-output-movement">
        <div>
          <dt>Última lectura</dt>
          <dd>{data.latest_reading_date ? date(data.latest_reading_date) : 'Sin lecturas'}</dd>
        </div>
      </dl>
    </div>
  );
}

function HistorySources({ data }: { data: MileageHistory }) {
  return (
    <details className="mileage-source">
      <summary>Procedencia</summary>
      <dl>
        <div>
          <dt>Archivo</dt>
          <dd>{data.source_file}</dd>
        </div>
        <div>
          <dt>Tabla</dt>
          <dd>{data.source_table}</dd>
        </div>
        <div>
          <dt>Lote</dt>
          <dd>{data.batch_key}</dd>
        </div>
      </dl>
      {data.items.length > 0 && (
        <ul>
          {data.items.map((day) => (
            <li key={day.reading_date}>
              <strong>{date(day.reading_date)}</strong>
              <ul>
                {day.source_rows.map((row) => (
                  <li key={row.row_number}>
                    Fila {number(row.row_number)} · <Distance value={row.distance_km} />
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      )}
    </details>
  );
}

function History({
  padron,
  calculation,
  offset,
  close,
  paginate,
}: {
  padron: string;
  calculation: string;
  offset: number;
  close: () => void;
  paginate: (offset: number) => void;
}) {
  const location = useLocation();
  const history = useQuery({
    queryKey: ['mileage-history', calculation, padron, offset],
    queryFn: ({ signal }) =>
      appApi<MileageHistory>(
        `${endpoint}/${encodeURIComponent(padron)}?${new URLSearchParams({ calculation_id: calculation, offset: String(offset), limit: String(historySize) })}`,
        { signal },
      ),
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  });
  const data = history.data;
  const vehicleLink = `/app/flota/vehiculos/${encodeURIComponent(padron)}?${new URLSearchParams({ vehicleCalculation: calculation, mileageReturn: location })}`;
  return (
    <Modal
      open
      title={`Padrón ${padron}`}
      description={data?.family ?? 'Historial de kilometraje'}
      className="data-output-modal mileage-dialog"
      closeOnOutside
      returnFocusId={`mileage-${padron}`}
      onClose={close}
    >
      <div className="data-output-body mileage-history">
        {history.error ? (
          <ErrorBox error={history.error} retry={() => void history.refetch()} />
        ) : !data ? (
          <Empty title="Consultando lecturas…" />
        ) : (
          <>
            <HistorySummary data={data} />
            <h3>Historial de lecturas</h3>
            {data.items.length ? (
              <div className="table-scroll">
                <table className="mileage-history-table">
                  <thead>
                    <tr>
                      <th scope="col">Fecha</th>
                      <th scope="col">Acumulado</th>
                      <th scope="col">Recorrido</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.items.map((day) => (
                      <tr key={day.reading_date}>
                        <td>{date(day.reading_date)}</td>
                        <td>{kilometers(day.accumulated_km)} km</td>
                        <td>
                          <Distance value={day.distance_km} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <Empty
                title={data.total ? 'Esta página no tiene lecturas' : 'Sin lecturas importadas'}
              />
            )}
            <Pages {...data} label="Páginas del historial" onChange={paginate} />
            <HistorySources data={data} />
            <footer className="data-output-detail-actions">
              <PartsLink className="button secondary" href={vehicleLink}>
                Abrir ficha del bus <ArrowUpRight size={15} />
              </PartsLink>
            </footer>
          </>
        )}
      </div>
    </Modal>
  );
}

function readMileageFilters(params: URLSearchParams) {
  const text = (key: string) => params.get(key) || '';
  return {
    query: text('query'),
    family: params.getAll('family'),
    observation: text('observation'),
    from: text('dateFrom'),
    to: text('dateTo'),
    calculation: text('mileageCalculation'),
    padron: text('mileagePadron'),
    offset: pageOffset(params.get('offset'), pageSize),
    historyOffset: pageOffset(params.get('mileageHistoryOffset'), historySize),
  };
}

type MileageFilters = ReturnType<typeof readMileageFilters>;
type ChangeMileageFilters = (changes: Record<string, string | string[]>, replace?: boolean) => void;

const mileageResultReset = { offset: '', mileagePadron: '', mileageHistoryOffset: '' };

function updateMileageLocation(changes: Record<string, string | string[]>, replace = false) {
  const { pathname, search } = window.location;
  const next = new URLSearchParams(search);
  for (const [key, value] of Object.entries(changes)) {
    next.delete(key);
    if (Array.isArray(value)) value.forEach((entry) => next.append(key, entry));
    else if (value) next.set(key, value);
  }
  navigate(pathname + (next.size ? `?${next}` : ''), false, replace);
}

function filterMileage(changes: Record<string, string | string[]>, replace = false) {
  updateMileageLocation({ ...mileageResultReset, ...changes }, replace);
}

function mileageListRequest(filters: MileageFilters, search: string) {
  const { offset, observation, from, to, calculation, family } = filters;
  const reader = queryParams({
    offset: String(offset),
    limit: String(pageSize),
    query: search,
    observation,
    date_from: from,
    date_to: to,
    calculation_id: calculation,
  });
  family.forEach((value) => reader.append('family', value));
  return reader.toString();
}

function mileageQueryError(filters: MileageFilters, invalidCalculation: boolean) {
  const { from, to } = filters;
  if (invalidCalculation) return 'La versión indicada no es válida. Actualiza los datos.';
  if (from && to && from > to) return 'La fecha inicial no puede ser posterior a la fecha final.';
  return null;
}

function useMileageList(filters: MileageFilters, enabled: boolean) {
  const { query, calculation } = filters;
  const [search, setSearch] = useState(query);
  useEffect(() => {
    const timer = setTimeout(() => setSearch(query), 250);
    return () => clearTimeout(timer);
  }, [query]);
  const reader = mileageListRequest(filters, search);
  const list = useQuery({
    queryKey: ['mileage', reader],
    queryFn: ({ signal }) => appApi<MileagePage>(`${endpoint}?${reader}`, { signal }),
    enabled,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  });
  const calculated = list.data?.calculation_id;
  useEffect(() => {
    if (!calculation && calculated) updateMileageLocation({ mileageCalculation: calculated }, true);
  }, [calculation, calculated]);
  return { list, resolved: calculation || calculated, searchPending: search !== query };
}

function useMileagePublication() {
  const active = useViewActive();
  const [refreshing, setRefreshing] = useState(false);
  const [refreshError, setRefreshError] = useState<Error | null>(null);
  const publication = usePublicationState();
  const latest = publication.data?.publications?.preventive_status?.calculation_id;

  async function refresh() {
    setRefreshing(true);
    setRefreshError(null);
    try {
      const latest = await appApi<MileagePage>(`${endpoint}?limit=1`);
      if (!active.current) return;
      filterMileage({ mileageCalculation: latest.calculation_id });
      void publication.refetch();
    } catch (error) {
      setRefreshError(error as Error);
    } finally {
      setRefreshing(false);
    }
  }
  return { latest, refreshing, refreshError, refresh };
}

function MileageFilterFields({
  values,
  families = [],
  filter,
}: {
  values: MileageFilters;
  families?: string[];
  filter: ChangeMileageFilters;
}) {
  const { query, family, observation, from, to } = values;
  return (
    <section className="data-output-panel mileage-filters" aria-label="Filtros de kilometraje">
      <label className="data-output-search">
        Buscar padrón
        <span>
          <Search size={17} />
          <input
            value={query}
            maxLength={100}
            onChange={(event) => filter({ query: event.target.value }, true)}
            placeholder="Ej. 805"
            title={searchHint}
          />
        </span>
      </label>
      <MultiSelectFilter
        label="Familia"
        emptyLabel="Todas"
        selected={family}
        options={families.map((value) => ({ value, label: value }))}
        onChange={(values) => filter({ family: values })}
      />
      <label>
        Lecturas
        <select
          value={observation}
          onChange={(event) => filter({ observation: event.target.value })}
        >
          <option value="">Todas</option>
          {Object.entries(observations).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <label>
        Última lectura desde
        <input
          type="date"
          value={from}
          onChange={(event) => filter({ dateFrom: event.target.value })}
        />
      </label>
      <label>
        Última lectura hasta
        <input
          type="date"
          value={to}
          onChange={(event) => filter({ dateTo: event.target.value })}
        />
      </label>
      <button
        className="text-button"
        onClick={() => filter({ query: '', family: [], observation: '', dateFrom: '', dateTo: '' })}
      >
        Limpiar
      </button>
    </section>
  );
}

function MileageRow({
  item,
  busy,
  selected,
  open,
}: {
  item: MileageVehicle;
  busy: boolean;
  selected: boolean;
  open: () => void;
}) {
  return (
    <tr className={selected ? 'selected' : undefined} onClick={open}>
      <td>
        <button
          id={`mileage-${item.padron}`}
          className="data-output-row-trigger"
          disabled={busy}
          onClick={(event) => {
            event.stopPropagation();
            open();
          }}
        >
          <strong>Padrón {item.padron}</strong>
        </button>
        {item.family && <small>{item.family}</small>}
      </td>
      <td>
        <strong>
          {item.accumulated_km == null ? '—' : `${kilometers(item.accumulated_km)} km`}
        </strong>
      </td>
      <td>{date(item.reading_date)}</td>
      <td>
        <Distance value={item.distance_km} />
      </td>
      <td>
        <span className={`mileage-observation ${item.observation}`}>
          {observations[item.observation]}
        </span>
      </td>
      <td>
        <ChevronRight size={17} aria-hidden="true" />
      </td>
    </tr>
  );
}

function MileageReadings({
  data,
  busy,
  padron,
  openHistory,
  onPage,
}: {
  data: MileagePage;
  busy: boolean;
  padron: string;
  openHistory: (padron: string) => void;
  onPage: (offset: number) => void;
}) {
  return (
    <section className="data-output-panel" aria-label="Lecturas por padrón" aria-busy={busy}>
      <p className="data-output-count">
        <span>
          {number(data.total)} {data.total === 1 ? 'bus' : 'buses'}
        </span>
        {data.latest_reading_date && (
          <small>Última fecha importada · {date(data.latest_reading_date)}</small>
        )}
      </p>
      {data.items.length ? (
        <div className="table-scroll">
          <table className="data-output-table mileage-table">
            <thead>
              <tr>
                <th scope="col">Bus</th>
                <th scope="col">Km acumulados</th>
                <th scope="col">Última lectura</th>
                <th scope="col">Recorrido del día</th>
                <th scope="col">Observación</th>
                <th scope="col" aria-label="Detalle" />
              </tr>
            </thead>
            <tbody>
              {data.items.map((item) => (
                <MileageRow
                  key={item.padron}
                  item={item}
                  busy={busy}
                  selected={padron === item.padron}
                  open={() => {
                    if (!busy) openHistory(item.padron);
                  }}
                />
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty
          title={data.total ? 'Esta página no tiene buses' : 'No hay buses con estos filtros'}
        />
      )}
      <Pages {...data} label="Páginas de buses" onChange={onPage} />
    </section>
  );
}

function MileageListState({
  list,
  queryError,
  busy,
  padron,
}: {
  list: UseQueryResult<MileagePage>;
  queryError: string | null;
  busy: boolean;
  padron: string;
}) {
  const { data, error, refetch } = list;
  if (queryError) return <ErrorBox error={new Error(queryError)} />;
  if (error) return <ErrorBox error={error} retry={() => void refetch()} />;
  if (!data) return <Empty title="Consultando kilometraje…" />;
  return (
    <MileageReadings
      data={data}
      busy={busy}
      padron={padron}
      openHistory={(value) =>
        updateMileageLocation({ mileagePadron: value, mileageHistoryOffset: '' })
      }
      onPage={(offset) => filterMileage({ offset: String(offset) })}
    />
  );
}

function MileagePublicationNotice({
  calculation,
  latest,
  invalidCalculation,
}: {
  calculation: string;
  latest?: string | null;
  invalidCalculation: boolean;
}) {
  if (!latest || !calculation || latest === calculation || invalidCalculation) return null;
  return (
    <p className="data-output-new-version" role="status">
      Hay una versión más reciente.
    </p>
  );
}

export default function Mileage() {
  const location = useLocation();
  const filters = readMileageFilters(new URL(location, window.location.origin).searchParams);
  const { calculation, padron, historyOffset } = filters;
  const invalidCalculation = Boolean(calculation && !uuid.test(calculation));
  const queryError = mileageQueryError(filters, invalidCalculation);
  const { list, resolved, searchPending } = useMileageList(filters, !queryError);
  const { latest, refreshing, refreshError, refresh } = useMileagePublication();
  const busy = refreshing || list.isFetching || searchPending;
  return (
    <section className="data-outputs mileage-view" aria-label="Kilometraje">
      <header className="page-heading">
        <div className="page-title-group">
          <span className="page-title-icon">
            <Gauge size={25} />
          </span>
          <div>
            <h1>Kilometraje</h1>
            <p>Consulta las lecturas y el recorrido de cada bus.</p>
          </div>
        </div>
        <button className="button secondary" disabled={refreshing} onClick={() => void refresh()}>
          <RefreshCw size={17} /> Actualizar datos
        </button>
      </header>
      <MileagePublicationNotice
        calculation={calculation}
        latest={latest}
        invalidCalculation={invalidCalculation}
      />
      {refreshError && <ErrorBox error={refreshError} retry={() => void refresh()} />}
      <MileageFilterFields values={filters} families={list.data?.families} filter={filterMileage} />
      <MileageListState list={list} queryError={queryError} busy={busy} padron={padron} />
      {padron && resolved && !invalidCalculation && (
        <History
          key={`${resolved}:${padron}`}
          padron={padron}
          calculation={resolved}
          offset={historyOffset}
          close={() => updateMileageLocation({ mileagePadron: '', mileageHistoryOffset: '' })}
          paginate={(value) => updateMileageLocation({ mileageHistoryOffset: String(value) })}
        />
      )}
    </section>
  );
}
