import { fleetPageCaption, fleetPageState } from './listControls';
import { kilometers } from './distanceFormat';
import { SiteLabels } from './SiteFilter';
import { useQuery } from '@tanstack/react-query';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { appApi, date } from './api';
import type {
  LiquidHistory,
  LiquidOutputs,
  LiquidReference,
  LiquidRow,
} from './liquidConsumptionApi';
import { sameReadScope } from './queryFilters';
import { Empty, ErrorBox, Modal } from './ui';
import { ConsumptionChart } from './LiquidConsumptionChart';
import './styles/liquid-consumption.css';

const fmt = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 2 });
const num = (value: number | null) => (value == null ? '—' : fmt.format(value));
function params(values: Record<string, string | number>) {
  return new URLSearchParams(Object.entries(values).map(([key, value]) => [key, String(value)]));
}
function Peer({ reference, excess }: { reference: LiquidReference; excess: number | null }) {
  return (
    <span title={`${reference.sample_count} otros buses · mínimo ${reference.minimum_samples}`}>
      {reference.value == null ? (
        <small>Referencia insuficiente</small>
      ) : (
        <>
          {num(reference.value)}
          {excess != null && (
            <small className={excess > 0 ? 'liquid-excess' : ''}>
              {' '}
              {excess > 0 ? '+' : ''}
              {num(excess)} %
            </small>
          )}
        </>
      )}
    </span>
  );
}
function Pager({
  offset,
  total,
  change,
  disabled = false,
}: {
  offset: number;
  total: number;
  change: (value: number) => void;
  disabled?: boolean;
}) {
  const state = fleetPageState(total, offset, 25, disabled);
  return (
    <div className="liquid-pager">
      <small>{fleetPageCaption(state.range, String(total))}</small>
      <button
        type="button"
        aria-label="Página anterior"
        disabled={state.previousDisabled}
        onClick={() => change(state.previous)}
      >
        <ChevronLeft size={18} />
      </button>
      <button
        type="button"
        aria-label="Página siguiente"
        disabled={state.nextDisabled}
        onClick={() => change(state.next)}
      >
        <ChevronRight size={18} />
      </button>
    </div>
  );
}

export interface LiquidDetailState {
  months: number;
  outputs: boolean;
  offset: number;
  from: string;
  to: string;
}

export function LiquidDetail({
  padron,
  sites,
  base,
  start,
  onClose,
  row: rankedRow,
  component,
  state: { months, outputs, offset, from, to },
  onStateChange,
  returnFocusId,
  onRecent,
}: {
  padron: string;
  sites: string[];
  base: Record<string, string>;
  start: string;
  onClose: () => void;
  row?: LiquidRow;
  component?: string;
  state: LiquidDetailState;
  onStateChange: (patch: Partial<LiquidDetailState>) => void;
  returnFocusId?: string;
  onRecent: () => void;
}) {
  function showOutputs(from: string, to: string) {
    onStateChange({ from, to, offset: 0, outputs: true });
  }
  const query = params({ ...base, months });
  sites.forEach((site) => query.append('site', site));
  const history = useQuery({
    staleTime: Infinity,
    queryKey: ['liquid-history', padron, query.toString()],
    queryFn: ({ signal }) =>
      appApi<LiquidHistory>(
        `/ficha/consumo-liquidos/padrones/${encodeURIComponent(padron)}?${query}`,
        { signal },
      ),
  });
  const latest = history.data?.items.at(-1);
  const row = rankedRow ?? (latest?.date_to === base.date_to ? latest.consumption : undefined);
  const windowStart = row?.window_start || start;
  const evidenceFrom = from || windowStart;
  const evidenceTo = to || base.date_to;
  return (
    <Modal
      wide
      open
      title={`Padrón ${padron} · ${component || 'Consumo de líquidos'}`}
      description={row?.family || 'Últimos 15.000 km'}
      onClose={onClose}
      closeOnOutside
      returnFocusId={returnFocusId}
      className="fleet-liquid-detail-dialog"
    >
      <div className="liquid-detail fleet-liquid-detail">
        {row && (
          <div className="fleet-liquid-detail-overview">
            <div>
              <span className={`badge ${row.status === 'review' ? 'orange' : 'neutral'}`}>
                {row.status === 'review' ? 'Por revisar' : 'Ventana completa'}
              </span>
              <SiteLabels sites={row.sites} />
              <h3>
                {num(row.quantity)} <small>GLN</small>
              </h3>
              <p>
                {date(row.window_start || null)} – {date(row.window_end || base.date_to)} ·{' '}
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
        )}
        <div className="liquid-toolbar">
          <label>
            Histórico
            <select
              aria-label="Histórico"
              value={months}
              onChange={(event) =>
                onStateChange({
                  months: Number(event.target.value),
                  outputs: false,
                  offset: 0,
                  from: '',
                  to: '',
                })
              }
            >
              {[3, 6, 12].map((n) => (
                <option key={n} value={n}>
                  {n} meses
                </option>
              ))}
            </select>
          </label>
          <button type="button" className="button secondary" onClick={onRecent}>
            Ver salidas recientes
          </button>
        </div>
        {history.error && <ErrorBox error={history.error} retry={() => void history.refetch()} />}
        {history.isPending && <p role="status">Cargando histórico…</p>}
        {history.data && (
          <>
            <ConsumptionChart history={history.data} unit={base.unit} />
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
                  {history.data.items.map((month) => {
                    const row = month.consumption;
                    const noDistance = month.no_distance_in_month;
                    const from = noDistance ? month.date_from : row.window_start || month.date_from;
                    const to = noDistance ? month.date_to : row.window_end || month.date_to;
                    return (
                      <tr
                        key={month.date_from}
                        className="fleet-liquid-month-row"
                        onClick={(event) => {
                          event.currentTarget.querySelector<HTMLButtonElement>('button')?.focus();
                          showOutputs(from, to);
                        }}
                      >
                        <td>
                          {month.date_from.slice(0, 7)}
                          {month.partial && <small>Parcial</small>}
                        </td>
                        <td>{date(noDistance ? null : row.window_start || null)}</td>
                        <td>{kilometers(noDistance ? null : row.distance_km)}</td>
                        <td title={noDistance ? undefined : row.issues.join('; ')}>
                          {num(noDistance ? 0 : row.rate_per_15000_km)}
                          {noDistance && <small>Sin recorrido en el mes</small>}
                        </td>
                        <td>{num(row.family_rate.value)}</td>
                        <td>{num(row.fleet_rate.value)}</td>
                        <td>
                          <button
                            type="button"
                            onClick={(event) => {
                              event.stopPropagation();
                              showOutputs(from, to);
                            }}
                          >
                            {noDistance ? 'Ver salidas del mes' : 'Ver salidas de la ventana'}
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </>
        )}
        <button
          type="button"
          className="button secondary"
          onClick={() => {
            if (outputs) onStateChange({ outputs: false, offset: 0, from: '', to: '' });
            else showOutputs(windowStart, base.date_to);
          }}
        >
          {outputs ? 'Ocultar salidas' : 'Salidas de los últimos 15.000 km'}
        </button>
        {outputs && (
          <section aria-label="Salidas del líquido">
            <h3>
              Salidas · {date(evidenceFrom)} – {date(evidenceTo)}
            </h3>
            <LiquidOutputRows
              padron={padron}
              calculation={base.calculation_id}
              liquid={base.liquid_id}
              unit={base.unit}
              from={evidenceFrom}
              to={evidenceTo}
              offset={offset}
              onPage={(offset) => onStateChange({ offset })}
            />
          </section>
        )}
      </div>
    </Modal>
  );
}

export function LiquidOutputRows({
  padron,
  calculation,
  liquid,
  unit = 'GLN',
  from,
  to,
  offset,
  onPage,
}: {
  padron: string;
  calculation: string;
  liquid: string;
  unit?: string;
  from: string;
  to: string;
  offset: number;
  onPage: (offset: number) => void;
}) {
  const evidenceQuery = params({
    calculation_id: calculation,
    liquid_id: liquid,
    unit,
    date_from: from,
    date_to: to,
    offset,
    limit: 25,
  });
  const evidence = useQuery({
    staleTime: Infinity,
    queryKey: ['liquid-evidence', padron, evidenceQuery.toString()],
    queryFn: ({ signal }) =>
      appApi<LiquidOutputs>(
        `/ficha/consumo-liquidos/padrones/${encodeURIComponent(padron)}/salidas?${evidenceQuery}`,
        { signal },
      ),
    placeholderData: (previous, previousQuery) =>
      sameReadScope(previousQuery?.queryKey.at(-1), evidenceQuery.toString())
        ? previous
        : undefined,
  });
  return (
    <>
      {evidence.error && <ErrorBox error={evidence.error} retry={() => void evidence.refetch()} />}
      {evidence.isPending && <p role="status">Cargando salidas…</p>}
      {evidence.data && (
        <>
          <div className="liquid-table-scroll">
            <table className="liquid-table" aria-label="Salidas del líquido">
              <thead>
                <tr>
                  <th>Fecha / OT</th>
                  <th>Producto registrado</th>
                  <th>Cantidad</th>
                </tr>
              </thead>
              <tbody>
                {evidence.data.items.map((row) => (
                  <tr key={row.source_row}>
                    <td>
                      {date(row.day)}
                      <small>{row.work_order || 'Sin OT'}</small>
                      <SiteLabels sites={row.site ? [row.site] : undefined} />
                    </td>
                    <td>
                      <strong>{row.description || 'Sin descripción registrada'}</strong>
                      <small>Código ERP · {row.code}</small>
                      {row.issue && <small className="liquid-excess">{row.issue}</small>}
                    </td>
                    <td
                      title={
                        row.original_quantity == null
                          ? undefined
                          : `Original ERP: ${num(row.original_quantity)} ${row.original_unit || 'Sin unidad'}`
                      }
                    >
                      {num(row.quantity)} {row.unit || 'Sin unidad'}
                      {row.assumed_unit && <small>Unidad asumida · {row.assumed_unit}</small>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {!evidence.data.total && <Empty title="Sin salidas en este periodo" />}
          <Pager
            offset={offset}
            total={evidence.data.total}
            change={onPage}
            disabled={evidence.isPlaceholderData}
          />
        </>
      )}
    </>
  );
}
