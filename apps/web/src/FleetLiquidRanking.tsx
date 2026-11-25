import { useRef } from 'react';
import type { UseQueryResult } from '@tanstack/react-query';
import { AlertTriangle, BusFront, ChevronRight, Gauge } from 'lucide-react';
import { date } from './api';
import { kilometers } from './distanceFormat';
import type { LiquidRanking, LiquidReference, LiquidRow } from './liquidConsumptionApi';
import { Empty, ErrorBox } from './ui';

const fmt = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 2 });
const num = (value: number | null) => (value == null ? '—' : fmt.format(value));

type View = 'comparable' | 'review';
type Sort = 'asc' | 'desc';
const pendingCounts = { comparable_count: null, review_count: null, total: 0 };

function RankingReference({
  value,
  difference,
  label,
}: {
  value: LiquidReference;
  difference: number | null;
  label: string;
}) {
  return (
    <span className="fleet-liquid-reference">
      <small>{label}</small>
      <strong>{value.value == null ? 'Referencia insuficiente' : `${num(value.value)} GLN`}</strong>
      <small>
        {difference != null && (
          <span className={difference > 0 ? 'liquid-excess' : ''}>
            {difference > 0 ? '+' : ''}
            {num(difference)} % ·{' '}
          </span>
        )}
        {value.sample_count} otros buses
        {value.value == null ? ` · mínimo ${value.minimum_samples}` : ''}
      </small>
    </span>
  );
}

function LiquidRankingRow({
  row,
  blocked,
  onOpen,
}: {
  row: LiquidRow;
  blocked: boolean;
  onOpen: (padron: string) => void;
}) {
  const review = row.status === 'review';
  return (
    <li>
      <button
        type="button"
        className="fleet-liquid-card"
        id={'liquid-bus-' + encodeURIComponent(row.padron)}
        disabled={blocked}
        aria-label={`Abrir consumo del padrón ${row.padron}`}
        onClick={(event) => {
          event.currentTarget.focus();
          onOpen(row.padron);
        }}
      >
        <span className="fleet-liquid-bus-icon">
          <BusFront size={24} aria-hidden="true" />
        </span>
        <span className="fleet-liquid-bus">
          <strong>Padrón {row.padron}</strong>
          <small>{row.family}</small>
          <span className={`badge ${review ? 'orange' : 'neutral'}`}>
            {review ? 'Por revisar' : `Puesto ${row.rank ?? '—'}`}
          </span>
        </span>
        <span className="fleet-liquid-quantity">
          <strong>
            {num(row.quantity)} <small>GLN</small>
          </strong>
          <small>
            {row.status === 'comparable'
              ? 'en los últimos 15.000 km'
              : `${kilometers(row.distance_km)} km registrados`}
          </small>
          {review && <small>Sin tasa comparable</small>}
        </span>
        <RankingReference
          value={row.family_rate}
          difference={row.family_difference_percent}
          label="Promedio familia"
        />
        <RankingReference
          value={row.fleet_rate}
          difference={row.fleet_difference_percent}
          label="Promedio flota"
        />
        {row.issues.length > 0 && (
          <span className="fleet-liquid-issues">{row.issues.join(' · ')}</span>
        )}
        <ChevronRight size={18} aria-hidden="true" />
      </button>
    </li>
  );
}

function RankingSummary({
  data,
  end,
  fetching,
}: {
  data: LiquidRanking | undefined;
  end: string;
  fetching: boolean;
}) {
  const counts = data ?? pendingCounts;
  return (
    <div className="fleet-liquid-summary" aria-busy={fetching}>
      <div>
        <span>
          <Gauge size={18} aria-hidden="true" /> Ventana por bus
        </span>
        <strong>15.000 km</strong>
        <small>Hasta {date(end)}</small>
      </div>
      <div>
        <span>
          <BusFront size={18} aria-hidden="true" /> Buses comparables
        </span>
        <strong>{num(counts.comparable_count)}</strong>
        <small>Con ventana completa y datos válidos</small>
      </div>
      <div>
        <span>
          <AlertTriangle size={18} aria-hidden="true" /> Por revisar
        </span>
        <strong>{num(counts.review_count)}</strong>
        <small>Ventana incompleta o datos por revisar</small>
      </div>
    </div>
  );
}

function RankingControls({
  data,
  view,
  sort,
  fetching,
  onView,
  onSort,
}: {
  data: LiquidRanking | undefined;
  view: View;
  sort: Sort;
  fetching: boolean;
  onView: (view: View) => void;
  onSort: (sort: Sort) => void;
}) {
  const counts = data ?? pendingCounts;
  return (
    <div className="fleet-liquid-result-bar">
      <div className="liquid-tabs" role="group" aria-label="Vista de consumo">
        <button
          type="button"
          aria-pressed={view === 'comparable'}
          onClick={() => onView('comparable')}
        >
          Ranking <span>{num(counts.comparable_count)}</span>
        </button>
        <button type="button" aria-pressed={view === 'review'} onClick={() => onView('review')}>
          Por revisar <span>{num(counts.review_count)}</span>
        </button>
      </div>
      <div className="fleet-liquid-result-actions">
        {view === 'comparable' && (
          <label className="fleet-liquid-result-order">
            Orden
            <select
              value={sort}
              onChange={(event) => onSort(event.target.value === 'asc' ? 'asc' : 'desc')}
            >
              <option value="desc">Mayor consumo</option>
              <option value="asc">Menor consumo</option>
            </select>
          </label>
        )}
        <small role="status">{fetching ? 'Consultando…' : `${num(counts.total)} buses`}</small>
      </div>
    </div>
  );
}

function RankingPager({
  data,
  offset,
  fetching,
  onPage,
}: {
  data: LiquidRanking;
  offset: number;
  fetching: boolean;
  onPage: (offset: number) => void;
}) {
  return (
    <nav className="pagination" aria-label="Páginas del consumo">
      <span>
        {data.total && data.offset < data.total
          ? `${data.offset + 1}–${Math.min(data.offset + data.limit, data.total)} de ${data.total}`
          : '0 resultados'}
      </span>
      {(data.total > 25 || offset > 0) && (
        <div>
          <button
            className="button secondary"
            disabled={!offset || fetching}
            onClick={() => onPage(Math.max(0, offset - 25))}
          >
            Anterior
          </button>
          <button
            className="button secondary"
            disabled={offset + 25 >= data.total || fetching}
            onClick={() => onPage(offset + 25)}
          >
            Siguiente
          </button>
        </div>
      )}
    </nav>
  );
}

export function FleetLiquidRanking({
  ranking,
  end,
  offset,
  view,
  sort,
  blocked,
  onView,
  onSort,
  onOpen,
  onPage,
}: {
  ranking: UseQueryResult<LiquidRanking>;
  end: string;
  offset: number;
  view: View;
  sort: Sort;
  blocked: boolean;
  onView: (view: View) => void;
  onSort: (sort: Sort) => void;
  onOpen: (padron: string) => void;
  onPage: (offset: number) => void;
}) {
  const results = useRef<HTMLElement>(null);
  const { data, error, isFetching, isPending, refetch } = ranking;
  return (
    <>
      <RankingSummary data={data} end={end} fetching={isFetching} />
      <article className="fleet-liquid-results" ref={results}>
        <RankingControls
          data={data}
          view={view}
          sort={sort}
          fetching={isFetching}
          onView={onView}
          onSort={onSort}
        />
        {data?.activity_from && (
          <p className="fleet-liquid-activity">
            Solo buses con recorrido del {date(data.activity_from)} al {date(data.date_to)}.
          </p>
        )}
        {error && <ErrorBox error={error} retry={() => void refetch()} />}
        {isPending && <Empty title="Consultando ranking…" />}
        {data && (
          <>
            <ul
              className="fleet-liquid-list"
              aria-label="Ranking de consumo por bus"
              aria-busy={isFetching}
            >
              {data.items.map((row) => (
                <LiquidRankingRow key={row.padron} row={row} blocked={blocked} onOpen={onOpen} />
              ))}
            </ul>
            {!data.items.length && (
              <Empty
                title={
                  view === 'review'
                    ? 'Sin buses pendientes de revisión'
                    : 'Sin buses comparables para estos filtros'
                }
              />
            )}
            <RankingPager
              data={data}
              offset={offset}
              fetching={isFetching}
              onPage={(value) => {
                onPage(value);
                results.current?.scrollIntoView({ block: 'start' });
              }}
            />
          </>
        )}
      </article>
      <details className="fleet-liquid-method">
        <summary>Criterios del cálculo</summary>
        <p>
          Galones retirados en los últimos 15.000 km de cada bus; incluye cambios y rellenos.
          Familia y flota son promedios de otros buses comparables, excluyendo el propio padrón. No
          se extrapolan ventanas incompletas ni se interpreta una salida como consumo real del
          motor.
        </p>
        <p>
          Litros convertidos a galón US: 1 GLN = 3,785411784 L. El detalle conserva las cantidades y
          unidades originales. Cada cierre mensual evalúa su propia ventana de 15.000 km, no la suma
          del mes.
        </p>
      </details>
    </>
  );
}
