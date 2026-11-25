import { kilometers } from './distanceFormat';
import { SiteLabels } from './SiteFilter';
import { useQuery } from '@tanstack/react-query';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { useState } from 'react';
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
  return (
    <div className="liquid-pager">
      <small>
        {total ? `${offset + 1}–${Math.min(offset + 25, total)} de ${total}` : '0 resultados'}
      </small>
      <button
        type="button"
        aria-label="Página anterior"
        disabled={disabled || !offset}
        onClick={() => change(offset - 25)}
      >
        <ChevronLeft size={18} />
      </button>
      <button
        type="button"
        aria-label="Página siguiente"
        disabled={disabled || offset + 25 >= total}
        onClick={() => change(offset + 25)}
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
  sites = [],
  base,
  start,
  onClose,
  modern = false,
  row: rankedRow,
  component,
  state,
  onStateChange,
  returnFocusId,
  onRecent,
}: {
  padron: string;
  sites?: string[];
  base: Record<string, string>;
  start: string;
  onClose: () => void;
  modern?: boolean;
  row?: LiquidRow;
  component?: string;
  state?: LiquidDetailState;
  onStateChange?: (patch: Partial<LiquidDetailState>) => void;
  returnFocusId?: string;
  onRecent?: () => void;
}) {
  const [localMonths, setLocalMonths] = useState(6);
  const metric = 'rate';
  const [localOutputs, setLocalOutputs] = useState(false);
  const [localOffset, setLocalOffset] = useState(0);
  const [localPeriod, setLocalPeriod] = useState({ start, end: base.date_to });
  const months = state?.months ?? localMonths,
    outputs = state?.outputs ?? localOutputs,
    offset = state?.offset ?? localOffset;
  const setMonths = (value: number) =>
    onStateChange
      ? onStateChange({ months: value, outputs: false, offset: 0, from: '', to: '' })
      : setLocalMonths(value);
  const setOffset = (value: number) =>
    onStateChange ? onStateChange({ offset: value }) : setLocalOffset(value);
  function showOutputs(from: string, to: string) {
    if (onStateChange) onStateChange({ from, to, offset: 0, outputs: true });
    else {
      setLocalPeriod({ start: from, end: to });
      setLocalOffset(0);
      setLocalOutputs(true);
    }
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
  const evidencePeriod = state
    ? { start: state.from || windowStart, end: state.to || base.date_to }
    : localPeriod;
  return (
    <Modal
      wide
      open
      title={
        modern
          ? `Padrón ${padron} · ${component || 'Consumo de líquidos'}`
          : `Consumo · Padrón ${padron}`
      }
      description={
        modern
          ? row?.family || 'Últimos 15.000 km'
          : 'Últimos 15.000 km al cierre de cada mes · GLN'
      }
      onClose={onClose}
      closeOnOutside={modern}
      returnFocusId={returnFocusId}
      className={modern ? 'fleet-liquid-detail-dialog' : ''}
    >
      <div className={`liquid-detail ${modern ? 'fleet-liquid-detail' : ''}`}>
        {modern && row && (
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
              aria-label={modern ? 'Histórico' : undefined}
              value={months}
              onChange={(e) => setMonths(Number(e.target.value))}
            >
              {[3, 6, 12].map((n) => (
                <option key={n} value={n}>
                  {n} meses
                </option>
              ))}
            </select>
          </label>
          {onRecent && (
            <button type="button" className="button secondary" onClick={onRecent}>
              Ver salidas recientes
            </button>
          )}
        </div>
        {history.error && <ErrorBox error={history.error} retry={() => void history.refetch()} />}
        {history.isPending && <p role="status">Cargando histórico…</p>}
        {history.data && (
          <>
            <ConsumptionChart history={history.data} metric={metric} unit={base.unit} />
            <div className="liquid-table-scroll">
              <table
                className="liquid-table"
                aria-label={modern ? 'Histórico mensual del líquido' : undefined}
              >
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
                        className={modern ? 'fleet-liquid-month-row' : ''}
                        onClick={
                          modern
                            ? (event) => {
                                event.currentTarget
                                  .querySelector<HTMLButtonElement>('button')
                                  ?.focus();
                                showOutputs(from, to);
                              }
                            : undefined
                        }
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
                              if (modern) event.stopPropagation();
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
          className={modern ? 'button secondary' : undefined}
          onClick={() => {
            if (outputs) {
              if (onStateChange) onStateChange({ outputs: false, offset: 0, from: '', to: '' });
              else setLocalOutputs(false);
            } else showOutputs(windowStart, base.date_to);
          }}
        >
          {outputs ? 'Ocultar salidas' : 'Salidas de los últimos 15.000 km'}
        </button>
        {outputs && (
          <section aria-label="Salidas del líquido">
            <h3>
              Salidas · {date(evidencePeriod.start)} – {date(evidencePeriod.end)}
            </h3>
            <LiquidOutputRows
              padron={padron}
              calculation={base.calculation_id}
              liquid={base.liquid_id}
              unit={base.unit}
              from={evidencePeriod.start}
              to={evidencePeriod.end}
              offset={offset}
              onPage={setOffset}
              modern={modern}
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
  modern = true,
}: {
  padron: string;
  calculation: string;
  liquid: string;
  unit?: string;
  from: string;
  to: string;
  offset: number;
  onPage: (offset: number) => void;
  modern?: boolean;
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
                  <th>{modern ? 'Producto registrado' : 'Código / descripción ERP'}</th>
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
                      {modern ? (
                        <>
                          <strong>{row.description || 'Sin descripción registrada'}</strong>
                          <small>Código ERP · {row.code}</small>
                        </>
                      ) : (
                        <>
                          {row.code}
                          <small>{row.description}</small>
                        </>
                      )}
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
