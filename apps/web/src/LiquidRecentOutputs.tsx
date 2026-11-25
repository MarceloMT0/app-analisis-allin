import { useEffect, useMemo, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ArrowLeft, BusFront, ChevronDown, ChevronRight } from 'lucide-react';
import { appApi, date } from './api';
import { kilometers } from './distanceFormat';
import { LiquidOutputRows } from './LiquidConsumption';
import {
  LiquidComparisonChart,
  liquidSeries,
  type LiquidChartPoint,
} from './LiquidConsumptionChart';
import type {
  LiquidOptions,
  LiquidRecent,
  LiquidRecentRanking,
  LiquidReference,
} from './liquidConsumptionApi';
import { queryParams, sameReadScope } from './queryFilters';
import { searchHint } from './textSearch';
import { Empty, ErrorBox } from './ui';

const number = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 2 });
const shortDay = new Intl.DateTimeFormat('es-PE', {
  day: 'numeric',
  month: 'short',
  timeZone: 'UTC',
});
const volume = (value: number | null, missing = 'Cantidad por revisar') =>
  value === null ? missing : `${number.format(value)} GLN`;
const peers = (reference: LiquidReference) => volume(reference.value, 'Referencia insuficiente');
const toKm = (value: number | null) => (value === null ? 'Por revisar' : `${kilometers(value)} km`);
const prefix = '/ficha/consumo-liquidos/recientes';

export function LiquidRecentOutputs({
  metadata,
  liquidId,
  padron,
  days,
  selectedDate,
  filter,
  offset,
  onLiquid,
  onPadron,
  onDays,
  onDay,
  onFilter,
  onPage,
}: {
  metadata: LiquidOptions;
  liquidId: string;
  padron: string;
  days: '7' | '14';
  selectedDate: string;
  filter: string;
  offset: number;
  onLiquid: (value: string) => void;
  onPadron: (value: string) => void;
  onDays: (value: '7' | '14') => void;
  onDay: (value: string) => void;
  onFilter: (value: string) => void;
  onPage: (offset: number) => void;
}) {
  const [search, setSearch] = useState(filter);
  const searchInput = useRef<HTMLInputElement>(null);
  const back = useRef<HTMLButtonElement>(null);
  const previousPadron = useRef(padron);
  useEffect(() => setSearch(filter), [filter]);
  useEffect(() => {
    if (padron || search === filter) return;
    const timer = setTimeout(() => onFilter(search), 250);
    return () => clearTimeout(timer);
  }, [padron, search, filter, onFilter]);
  useEffect(() => {
    if (previousPadron.current === padron) return;
    (padron ? back.current : searchInput.current)?.focus();
    previousPadron.current = padron;
  }, [padron]);
  const calculation = metadata.calculation_id || '';
  const scope = { calculation_id: calculation, liquid_id: liquidId, days };
  const query = queryParams(scope);
  const ready = Boolean(calculation && liquidId && metadata.coverage_end);
  const rankingRequest = queryParams({
    ...scope,
    offset: String(offset),
    query: filter,
  }).toString();
  const ranking = useQuery<LiquidRecentRanking>({
    queryKey: ['liquid-recent', calculation, 'ranking', rankingRequest],
    enabled: ready && !padron,
    staleTime: Infinity,
    retry: false,
    placeholderData: (previous, previousQuery) =>
      sameReadScope(previousQuery?.queryKey.at(-1), rankingRequest) ? previous : undefined,
    queryFn: ({ signal }) =>
      appApi<LiquidRecentRanking>(`${prefix}/ranking?${rankingRequest}`, { signal }),
  });
  const data = useQuery({
    queryKey: ['liquid-recent', calculation, liquidId, padron, days],
    enabled: ready && Boolean(padron),
    staleTime: Infinity,
    retry: false,
    queryFn: ({ signal }) =>
      appApi<LiquidRecent>(`${prefix}/padrones/${encodeURIComponent(padron)}?${query}`, { signal }),
  });
  return (
    <section aria-label="Salidas recientes" className="fleet-liquid-recent">
      {padron && (
        <div className="fleet-liquid-recent-back">
          <button
            type="button"
            className="button secondary"
            ref={back}
            onClick={() => onPadron('')}
          >
            <ArrowLeft size={17} aria-hidden="true" />
            Volver al ranking
          </button>
          <h2>Padrón {padron}</h2>
        </div>
      )}
      <div
        className={`fleet-liquid-controls fleet-liquid-recent-filters${padron ? ' recent-detail-filters' : ''}`}
      >
        <label>
          Líquido
          <select value={liquidId} onChange={(event) => onLiquid(event.target.value)}>
            <option value="" disabled>
              Seleccionar líquido
            </option>
            {metadata.liquids.map((item) => (
              <option key={item.id} value={item.id}>
                {item.component} · {item.system}
              </option>
            ))}
          </select>
        </label>
        {!padron && (
          <label>
            Buscar padrón
            <input
              type="search"
              ref={searchInput}
              value={search}
              maxLength={100}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Ej. 566"
              title={searchHint}
            />
          </label>
        )}
        <label>
          Período
          <select
            value={days}
            onChange={(event) => onDays(event.target.value === '7' ? '7' : '14')}
          >
            <option value="14">Últimos 14 días</option>
            <option value="7">Últimos 7 días</option>
          </select>
        </label>
      </div>
      {!liquidId && <Empty title="Selecciona un líquido de esta publicación" />}
      {liquidId && !metadata.coverage_end && (
        <Empty title="No hay salidas y kilometraje publicados para un período común" />
      )}
      {!padron && ranking.error && (
        <ErrorBox error={ranking.error} retry={() => void ranking.refetch()} />
      )}
      {!padron && ranking.isLoading && <Empty title="Consultando ranking…" />}
      {!padron && ranking.data && (
        <RecentRanking
          data={ranking.data}
          onPadron={onPadron}
          onPage={onPage}
          busy={ranking.isFetching || search !== filter}
        />
      )}
      {data.error && <ErrorBox error={data.error} retry={() => void data.refetch()} />}
      {data.isLoading && <Empty title="Consultando salidas recientes…" />}
      {data.data && (
        <RecentComparison
          data={data.data}
          liquidId={liquidId}
          selectedDate={selectedDate}
          onDay={onDay}
        />
      )}
    </section>
  );
}

function RecentRanking({
  data,
  onPadron,
  onPage,
  busy,
}: {
  data: LiquidRecentRanking;
  onPadron: (value: string) => void;
  onPage: (offset: number) => void;
  busy: boolean;
}) {
  const results = useRef<HTMLElement>(null);
  function page(offset: number) {
    onPage(offset);
    results.current?.scrollIntoView({ block: 'start' });
  }
  return (
    <article className="fleet-liquid-results" ref={results} aria-busy={busy}>
      <div className="fleet-liquid-result-bar">
        <h2>Ranking de salidas recientes</h2>
        <small>
          {date(data.date_from)} – {date(data.date_to)} · {number.format(data.total)}{' '}
          {data.total === 1 ? 'bus' : 'buses'}
        </small>
      </div>
      {data.items.length > 0 ? (
        <ul className="fleet-liquid-list" aria-label="Ranking por padrón">
          {data.items.map((row) => (
            <li key={row.padron}>
              <button
                type="button"
                className="fleet-liquid-card fleet-liquid-recent-card"
                aria-label={`Abrir salidas del padrón ${row.padron}`}
                aria-describedby={`recent-liquid-quantity-${encodeURIComponent(row.padron)}`}
                disabled={busy}
                onClick={() => onPadron(row.padron)}
              >
                <span className="fleet-liquid-bus-icon">
                  <BusFront size={24} aria-hidden="true" />
                </span>
                <span className="fleet-liquid-bus">
                  <strong>Padrón {row.padron}</strong>
                  <small>{row.family}</small>
                  {row.rank !== null && <span className="badge neutral">Puesto {row.rank}</span>}
                </span>
                <span
                  className="fleet-liquid-quantity"
                  id={`recent-liquid-quantity-${encodeURIComponent(row.padron)}`}
                >
                  <small>Salidas del período</small>
                  <strong>{volume(row.quantity)}</strong>
                </span>
                <ChevronRight size={18} aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <Empty title="Sin padrones para esta búsqueda" />
      )}
      {(data.total > data.limit || data.offset > 0) && (
        <nav className="pagination" aria-label="Páginas del ranking de salidas recientes">
          <span>
            {data.items.length
              ? `${data.offset + 1}–${data.offset + data.items.length} de ${data.total}`
              : '0 resultados'}
          </span>
          <div>
            <button
              type="button"
              className="button secondary"
              disabled={!data.offset || busy}
              onClick={() => page(Math.max(0, data.offset - data.limit))}
            >
              Anterior
            </button>
            <button
              type="button"
              className="button secondary"
              disabled={data.offset + data.limit >= data.total || busy}
              onClick={() => page(data.offset + data.limit)}
            >
              Siguiente
            </button>
          </div>
        </nav>
      )}
    </article>
  );
}

function RecentComparison({
  data,
  liquidId,
  selectedDate,
  onDay,
}: {
  data: LiquidRecent;
  liquidId: string;
  selectedDate: string;
  onDay: (day: string) => void;
}) {
  const selected = data.items.find((item) => item.day === selectedDate) || data.items.at(-1);
  const points = useMemo(
    () =>
      data.items.map((item): LiquidChartPoint => ({
        key: item.day,
        label: shortDay.format(new Date(`${item.day}T12:00:00Z`)),
        title: date(item.day),
        values: [item.quantity, item.family_quantity.value, item.fleet_quantity.value],
        caption: `Recorrido del padrón · ${toKm(item.distance_km)}`,
      })),
    [data],
  );
  const totals = [
    {
      label: `Padrón ${data.padron}`,
      value: data.total.quantity,
      missing: 'Cantidad por revisar',
      detail: `${data.family} · ${toKm(data.total.distance_km)}`,
    },
    {
      label: 'Promedio familia',
      value: data.total.family_quantity.value,
      missing: 'Referencia insuficiente',
      detail: `${data.total.family_quantity.sample_count} otros buses`,
    },
    {
      label: 'Promedio flota',
      value: data.total.fleet_quantity.value,
      missing: 'Referencia insuficiente',
      detail: `${data.total.fleet_quantity.sample_count} otros buses`,
    },
  ];
  return (
    <>
      <div className="fleet-liquid-recent-period">
        <h2>
          {data.items.length === 1
            ? 'Total del día'
            : `Total de los últimos ${data.items.length} días`}
        </h2>
        <p>
          {date(data.date_from)} – {date(data.date_to)}
        </p>
      </div>
      <div className="fleet-liquid-summary fleet-liquid-recent-summary">
        {totals.map(({ label, value, detail, missing }, index) => (
          <div key={label}>
            <span>
              <i style={{ background: liquidSeries[index].color }} aria-hidden="true" />
              {label}
            </span>
            <strong className={value === null ? 'fleet-liquid-recent-unavailable' : undefined}>
              {volume(value, missing)}
            </strong>
            <small>{detail}</small>
          </div>
        ))}
      </div>
      <article className="fleet-liquid-results fleet-liquid-recent-panel">
        <h2>Salidas por día</h2>
        <LiquidComparisonChart
          items={points}
          padron={data.padron}
          unit="GLN"
          selectedDate={selected?.day}
          onSelect={onDay}
        />
      </article>
      {selected && (
        <RecentDayDetail
          key={`${data.calculation_id}:${liquidId}:${data.padron}`}
          data={data}
          liquidId={liquidId}
          selected={selected}
          onDay={onDay}
        />
      )}
    </>
  );
}

function RecentDayDetail({
  data,
  liquidId,
  selected,
  onDay,
}: {
  data: LiquidRecent;
  liquidId: string;
  selected: LiquidRecent['items'][number];
  onDay: (day: string) => void;
}) {
  const [outputs, setOutputs] = useState<{ day: string; offset: number } | null>(null);
  const showOutputs = outputs?.day === selected.day;
  return (
    <article className="fleet-liquid-results fleet-liquid-recent-panel" aria-label="Detalle diario">
      <div className="fleet-liquid-recent-period">
        <h2>Detalle del día</h2>
        <label>
          Día
          <select value={selected.day} onChange={(event) => onDay(event.target.value)}>
            {data.items.map((item) => (
              <option key={item.day} value={item.day}>
                {date(item.day)}
              </option>
            ))}
          </select>
        </label>
      </div>
      <dl className="fleet-liquid-recent-values">
        <div>
          <dt>Padrón {data.padron}</dt>
          <dd>{volume(selected.quantity)}</dd>
        </div>
        <div>
          <dt>Promedio familia</dt>
          <dd>{peers(selected.family_quantity)}</dd>
        </div>
        <div>
          <dt>Promedio flota</dt>
          <dd>{peers(selected.fleet_quantity)}</dd>
        </div>
        <div>
          <dt>Recorrido del padrón</dt>
          <dd>{toKm(selected.distance_km)}</dd>
        </div>
      </dl>
      <button
        type="button"
        className="button secondary"
        aria-expanded={showOutputs}
        onClick={() => setOutputs(showOutputs ? null : { day: selected.day, offset: 0 })}
      >
        <ChevronDown size={17} aria-hidden="true" />
        {showOutputs ? 'Ocultar salidas del día' : 'Ver salidas del día'}
      </button>
      {showOutputs && (
        <div className="fleet-liquid-recent-evidence">
          <LiquidOutputRows
            padron={data.padron}
            calculation={data.calculation_id}
            liquid={liquidId}
            from={selected.day}
            to={selected.day}
            offset={outputs.offset}
            onPage={(offset) => setOutputs({ day: selected.day, offset })}
          />
        </div>
      )}
    </article>
  );
}
