import type { UseQueryResult } from '@tanstack/react-query';
import { date } from './api';
import { kilometers } from './distanceFormat';
import { ConsumptionChart } from './LiquidConsumptionChart';
import type { LiquidHistory, LiquidReference, LiquidRow } from './liquidConsumptionApi';
import { liquidMonthWindow, type LiquidMonth } from './liquidEvidence';
import { liquidQuantity } from './LiquidOutputRows';
import { SiteLabels } from './SiteFilter';
import { ErrorBox } from './ui';

function Peer({ reference, excess }: { reference: LiquidReference; excess: number | null }) {
  return (
    <span title={`${reference.sample_count} otros buses · mínimo ${reference.minimum_samples}`}>
      {reference.value == null ? (
        <small>Referencia insuficiente</small>
      ) : (
        <>
          {liquidQuantity(reference.value)}
          {excess != null && (
            <small className={excess > 0 ? 'liquid-excess' : ''}>
              {' '}
              {excess > 0 ? '+' : ''}
              {liquidQuantity(excess)} %
            </small>
          )}
        </>
      )}
    </span>
  );
}

export function LiquidDetailOverview({ row, until }: { row: LiquidRow; until: string }) {
  const review = row.status === 'review';
  return (
    <div className="fleet-liquid-detail-overview">
      <div>
        <span className={`badge ${review ? 'orange' : 'neutral'}`}>
          {review ? 'Por revisar' : 'Ventana completa'}
        </span>
        <SiteLabels sites={row.sites} />
        <h3>
          {liquidQuantity(row.quantity)} <small>GLN</small>
        </h3>
        <p>
          {date(row.window_start || null)} – {date(row.window_end || until)} ·{' '}
          {kilometers(row.distance_km)} km
        </p>
        {row.issues.length > 0 && <p className="liquid-excess">{row.issues.join(' · ')}</p>}
      </div>
      <div className="fleet-liquid-detail-peers">
        <span>
          Promedio familia
          <strong>
            <Peer reference={row.family_rate} excess={row.family_difference_percent} />
          </strong>
        </span>
        <span>
          Promedio flota
          <strong>
            <Peer reference={row.fleet_rate} excess={row.fleet_difference_percent} />
          </strong>
        </span>
      </div>
    </div>
  );
}

function LiquidMonthRate({ month }: { month: LiquidMonth }) {
  const { consumption, no_distance_in_month: noDistance } = month;
  return (
    <td title={noDistance ? undefined : consumption.issues.join('; ')}>
      {liquidQuantity(noDistance ? 0 : consumption.rate_per_15000_km)}
      {noDistance && <small>Sin recorrido en el mes</small>}
    </td>
  );
}

type ShowEvidence = (from: string, to: string) => void;

function LiquidMonthRow({ month, onEvidence }: { month: LiquidMonth; onEvidence: ShowEvidence }) {
  const { from, to } = liquidMonthWindow(month);
  const row = month.consumption;
  const noDistance = month.no_distance_in_month;
  return (
    <tr
      className="fleet-liquid-month-row"
      onClick={(event) => {
        event.currentTarget.querySelector<HTMLButtonElement>('button')?.focus();
        onEvidence(from, to);
      }}
    >
      <td>
        {month.date_from.slice(0, 7)}
        {month.partial && <small>Parcial</small>}
      </td>
      <td>{date(noDistance ? null : row.window_start || null)}</td>
      <td>{kilometers(noDistance ? null : row.distance_km)}</td>
      <LiquidMonthRate month={month} />
      <td>{liquidQuantity(row.family_rate.value)}</td>
      <td>{liquidQuantity(row.fleet_rate.value)}</td>
      <td>
        <button
          type="button"
          onClick={(event) => {
            event.stopPropagation();
            onEvidence(from, to);
          }}
        >
          {noDistance ? 'Ver salidas del mes' : 'Ver salidas de la ventana'}
        </button>
      </td>
    </tr>
  );
}

export function LiquidMonthlyHistory({
  history,
  unit,
  onEvidence,
}: {
  history: UseQueryResult<LiquidHistory>;
  unit: string;
  onEvidence: ShowEvidence;
}) {
  return (
    <>
      {history.error && <ErrorBox error={history.error} retry={() => void history.refetch()} />}
      {history.isPending && <p role="status">Cargando histórico…</p>}
      {history.data && (
        <>
          <ConsumptionChart history={history.data} unit={unit} />
          <div className="liquid-table-scroll">
            <table className="liquid-table" aria-label="Histórico mensual del líquido">
              <thead>
                <tr>
                  <th>Mes</th>
                  <th>Desde</th>
                  <th>Km</th>
                  <th>GLN / 15.000 km</th>
                  <th>Prom. familia</th>
                  <th>Prom. flota</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {history.data.items.map((month) => (
                  <LiquidMonthRow key={month.date_from} month={month} onEvidence={onEvidence} />
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </>
  );
}
