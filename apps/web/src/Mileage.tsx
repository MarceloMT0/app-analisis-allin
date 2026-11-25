import { kilometers } from './distanceFormat';
import { useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ArrowUpRight, ChevronRight, Gauge, RefreshCw, Search } from 'lucide-react';
import { appApi, date, number } from './api';
import { PartsLink } from './FleetPartsNavigation';
import { MultiSelectFilter } from './MultiSelectFilter';
import { navigate, useLocation, useViewActive } from './navigation';
import { usePublicationState } from './publicationState';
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
                  <dd>
                    {data.latest_reading_date ? date(data.latest_reading_date) : 'Sin lecturas'}
                  </dd>
                </div>
              </dl>
            </div>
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

export default function Mileage() {
  const active = useViewActive();
  const location = useLocation();
  const url = new URL(location, window.location.origin);
  const params = url.searchParams;
  const query = params.get('query') || '';
  const family = params.getAll('family');
  const observation = params.get('observation') || '';
  const from = params.get('dateFrom') || '';
  const to = params.get('dateTo') || '';
  const calculation = params.get('mileageCalculation') || '';
  const padron = params.get('mileagePadron') || '';
  const offset = pageOffset(params.get('offset'), pageSize);
  const historyOffset = pageOffset(params.get('mileageHistoryOffset'), historySize);
  const [search, setSearch] = useState(query);
  const [refreshing, setRefreshing] = useState(false);
  const [refreshError, setRefreshError] = useState<Error | null>(null);
  const publication = usePublicationState();

  useEffect(() => {
    const timer = setTimeout(() => setSearch(query), 250);
    return () => clearTimeout(timer);
  }, [query]);

  function update(changes: Record<string, string | string[]>, replace = false) {
    const next = new URLSearchParams(window.location.search);
    for (const [key, value] of Object.entries(changes)) {
      next.delete(key);
      if (Array.isArray(value)) value.forEach((entry) => next.append(key, entry));
      else if (value) next.set(key, value);
    }
    navigate(url.pathname + (next.size ? `?${next}` : ''), false, replace);
  }

  function filter(changes: Record<string, string | string[]>, replace = false) {
    update({ offset: '', mileagePadron: '', mileageHistoryOffset: '', ...changes }, replace);
  }

  const reader = new URLSearchParams({ offset: String(offset), limit: String(pageSize) });
  if (search) reader.set('query', search);
  if (observation) reader.set('observation', observation);
  if (from) reader.set('date_from', from);
  if (to) reader.set('date_to', to);
  if (calculation) reader.set('calculation_id', calculation);
  family.forEach((value) => reader.append('family', value));
  const invalidCalculation = Boolean(calculation && !uuid.test(calculation));
  const invalidDates = Boolean(from && to && from > to);
  const list = useQuery({
    queryKey: ['mileage', reader.toString()],
    queryFn: ({ signal }) => appApi<MileagePage>(`${endpoint}?${reader}`, { signal }),
    enabled: !invalidCalculation && !invalidDates,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  });
  const data = list.data;
  const resolved = calculation || data?.calculation_id;
  useEffect(() => {
    if (!calculation && data?.calculation_id)
      update({ mileageCalculation: data.calculation_id }, true);
  }, [calculation, data?.calculation_id]);

  async function refresh() {
    setRefreshing(true);
    setRefreshError(null);
    try {
      const latest = await appApi<MileagePage>(`${endpoint}?limit=1`);
      if (!active.current) return;
      filter({ mileageCalculation: latest.calculation_id });
      void publication.refetch();
    } catch (error) {
      setRefreshError(error as Error);
    } finally {
      setRefreshing(false);
    }
  }

  const busy = refreshing || list.isFetching || search !== query;
  const latest = publication.data?.publications?.preventive_status?.calculation_id;
  function openHistory(value: string) {
    if (!busy) update({ mileagePadron: value, mileageHistoryOffset: '' });
  }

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
      {latest && calculation && latest !== calculation && !invalidCalculation && (
        <p className="data-output-new-version" role="status">
          Hay una versión más reciente.
        </p>
      )}
      {refreshError && <ErrorBox error={refreshError} retry={() => void refresh()} />}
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
          options={(data?.families ?? []).map((value) => ({ value, label: value }))}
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
          onClick={() =>
            filter({ query: '', family: [], observation: '', dateFrom: '', dateTo: '' })
          }
        >
          Limpiar
        </button>
      </section>
      {invalidCalculation || invalidDates ? (
        <ErrorBox
          error={
            new Error(
              invalidCalculation
                ? 'La versión indicada no es válida. Actualiza los datos.'
                : 'La fecha inicial no puede ser posterior a la fecha final.',
            )
          }
        />
      ) : list.error ? (
        <ErrorBox error={list.error} retry={() => void list.refetch()} />
      ) : !data ? (
        <Empty title="Consultando kilometraje…" />
      ) : (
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
                    <tr
                      key={item.padron}
                      className={padron === item.padron ? 'selected' : undefined}
                      onClick={() => openHistory(item.padron)}
                    >
                      <td>
                        <button
                          id={`mileage-${item.padron}`}
                          className="data-output-row-trigger"
                          disabled={busy}
                          onClick={(event) => {
                            event.stopPropagation();
                            openHistory(item.padron);
                          }}
                        >
                          <strong>Padrón {item.padron}</strong>
                        </button>
                        {item.family && <small>{item.family}</small>}
                      </td>
                      <td>
                        <strong>
                          {item.accumulated_km == null
                            ? '—'
                            : `${kilometers(item.accumulated_km)} km`}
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
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty
              title={data.total ? 'Esta página no tiene buses' : 'No hay buses con estos filtros'}
            />
          )}
          <Pages
            {...data}
            label="Páginas de buses"
            onChange={(value) => filter({ offset: String(value) })}
          />
        </section>
      )}
      {padron && resolved && !invalidCalculation && (
        <History
          key={`${resolved}:${padron}`}
          padron={padron}
          calculation={resolved}
          offset={historyOffset}
          close={() => update({ mileagePadron: '', mileageHistoryOffset: '' })}
          paginate={(value) => update({ mileageHistoryOffset: String(value) })}
        />
      )}
    </section>
  );
}
