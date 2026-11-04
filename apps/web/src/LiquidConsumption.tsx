import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { ChevronLeft, ChevronRight, Info, RefreshCw } from 'lucide-react';
import { useEffect, useState } from 'react';
import { appApi, date } from './api';
import type {
  LiquidHistory,
  LiquidOptions,
  LiquidOutputs,
  LiquidRanking,
  LiquidReference,
} from './liquidConsumptionApi';
import { MultiSelectFilter } from './MultiSelectFilter';
import { useViewState } from './navigation';
import { Empty, ErrorBox, Modal } from './ui';
import './styles/liquid-consumption.css';

const fmt = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 2 });
const num = (value: number | null) => (value == null ? '—' : fmt.format(value));
function params(values: Record<string, string | number>) {
  return new URLSearchParams(Object.entries(values).map(([key, value]) => [key, String(value)]));
}
function Peer({ reference, excess }: { reference: LiquidReference; excess: number | null }) {
  return (
    <span title={`${reference.sample_count} buses · mínimo ${reference.minimum_samples}`}>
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

export default function LiquidConsumption() {
  const [liquidId, setLiquidId] = useViewState('liquid', '');
  const [until, setUntil] = useViewState('until', '');
  const [families, setFamilies] = useViewState<string[]>('family', []);
  const [view, setView] = useViewState('view', 'comparable');
  const [offset, setOffset] = useState(0);
  const [padron, setPadron] = useViewState('vehicle', '');
  const [pinned, setPinned] = useState<LiquidOptions | null>(null);
  const options = useQuery({
    queryKey: ['liquid-options'],
    queryFn: ({ signal }) => appApi<LiquidOptions>('/ficha/consumo-liquidos/opciones', { signal }),
  });
  useEffect(() => {
    if (!pinned && options.data?.available) setPinned(options.data);
  }, [pinned, options.data]);
  const metadata = pinned || options.data;
  const liquid =
    metadata?.liquids.find((x) => x.id === liquidId) ||
    metadata?.liquids.find((x) => x.component === 'ACEITE MOTOR') ||
    metadata?.liquids[0];
  const unit = 'GLN';
  const end = until || metadata?.coverage_end || '';
  const base = {
    calculation_id: metadata?.calculation_id || '',
    liquid_id: liquid?.id || '',
    unit,
    date_to: end,
  };
  const query = params({ ...base, offset, limit: 25, view });
  families.forEach((f) => query.append('family', f));
  const ready = Boolean(metadata?.available && end);
  const ranking = useQuery({
    staleTime: Infinity,
    queryKey: ['liquid-ranking', query.toString()],
    enabled: ready,
    queryFn: ({ signal }) =>
      appApi<LiquidRanking>(`/ficha/consumo-liquidos/ranking?${query}`, { signal }),
    placeholderData: keepPreviousData,
  });
  function reset() {
    setOffset(0);
    setPadron('');
    if (!pinned && metadata) setPinned(metadata);
  }
  const newer = pinned && options.data?.calculation_id !== pinned.calculation_id;
  return (
    <section className="liquid-workspace">
      <header className="liquid-header">
        <div>
          <h2>Ranking por padrón</h2>
          <small>Datos al {date(metadata?.coverage_end || null)}</small>
        </div>
        <div className="liquid-actions">
          <span
            tabIndex={0}
            role="img"
            aria-label="Información del cálculo"
            title="Últimos 15.000 km de cada bus. Referencias: promedio de otros buses con ventana completa. Salidas ubicadas al kilometraje de cierre de su día; sin prorratear OT. 1 galón = 3,785411784 L."
          >
            <Info size={18} />
          </span>
          <button
            type="button"
            onClick={async () => {
              const result = await options.refetch();
              setPinned(result.data || null);
              setOffset(0);
              setPadron('');
            }}
          >
            <RefreshCw size={16} /> {newer ? 'Actualizar publicación' : 'Actualizar vista'}
          </button>
        </div>
      </header>
      {options.error && <ErrorBox error={options.error} />}
      {options.isPending ? (
        <p role="status">Cargando…</p>
      ) : !metadata?.available ? (
        <Empty title="Pendiente de cálculo" />
      ) : !liquid ? (
        <Empty title="No hay componentes configurados como líquidos" />
      ) : (
        <>
          <div className="liquid-filters">
            <label>
              Líquido
              <select
                value={liquid.id}
                onChange={(e) => {
                  reset();
                  setLiquidId(e.target.value);
                }}
              >
                {metadata.liquids.map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.component} · {x.system}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Hasta
              <input
                type="date"
                value={end}
                max={metadata.coverage_end || undefined}
                onChange={(e) => {
                  reset();
                  setUntil(e.target.value);
                }}
              />
            </label>
            <MultiSelectFilter
              label="Familia"
              emptyLabel="Todas las familias"
              options={metadata.families.map((f) => ({ value: f, label: f }))}
              selected={families}
              onChange={(value) => {
                reset();
                setFamilies(value);
              }}
            />
          </div>
          <div className="liquid-toolbar">
            <div className="liquid-tabs">
              {(['comparable', 'review'] as const).map((value) => (
                <button
                  type="button"
                  aria-pressed={view === value}
                  key={value}
                  onClick={() => {
                    reset();
                    setView(value);
                  }}
                >
                  {value === 'comparable'
                    ? `Ranking (${ranking.data?.comparable_count ?? '…'})`
                    : `Por revisar (${ranking.data?.review_count ?? '…'})`}
                </button>
              ))}
            </div>
            <small role="status">
              {ranking.isFetching ? 'Actualizando…' : 'Últimos 15.000 km'}
            </small>
          </div>
          {ranking.error && <ErrorBox error={ranking.error} />}
          {ranking.data && (
            <>
              <div className="liquid-table-scroll">
                <table className="liquid-table">
                  <thead>
                    <tr>
                      <th>#</th>
                      <th>Padrón / familia</th>
                      <th>Cantidad ({unit})</th>
                      <th>Recorrido</th>
                      <th>{unit} / 15.000 km</th>
                      <th>Prom. familia</th>
                      <th>Prom. flota</th>
                    </tr>
                  </thead>
                  <tbody>
                    {ranking.data.items.map((row) => (
                      <tr key={row.padron}>
                        <td>{row.rank ?? '—'}</td>
                        <td>
                          <button
                            type="button"
                            disabled={ranking.isPlaceholderData || ranking.isError}
                            onClick={() => {
                              if (metadata) setPinned(metadata);
                              setPadron(row.padron);
                            }}
                          >
                            Padrón {row.padron}
                          </button>
                          <small>{row.family}</small>
                          {row.issues.map((issue) => (
                            <small key={issue} className="liquid-excess">
                              {issue}
                            </small>
                          ))}
                        </td>
                        <td>{num(row.quantity)}</td>
                        <td>{num(row.distance_km)} km</td>
                        <td>
                          <strong>{num(row.rate_per_15000_km)}</strong>
                        </td>
                        <td>
                          <Peer
                            reference={row.family_rate}
                            excess={row.family_difference_percent}
                          />
                        </td>
                        <td>
                          <Peer reference={row.fleet_rate} excess={row.fleet_difference_percent} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {!ranking.data.items.length && (
                <Empty
                  title={
                    view === 'review'
                      ? 'Sin buses pendientes de revisión'
                      : 'Sin buses con 15.000 km completos y datos válidos'
                  }
                />
              )}
              <Pager
                offset={offset}
                total={ranking.data.total}
                change={setOffset}
                disabled={ranking.isPlaceholderData}
              />
            </>
          )}
          {padron && ready && (
            <LiquidDetail
              key={`${metadata.calculation_id}-${liquid.id}-${unit}-${padron}-${end}`}
              padron={padron}
              base={base}
              start={ranking.data?.items.find((row) => row.padron === padron)?.window_start || end}
              onClose={() => setPadron('')}
            />
          )}
        </>
      )}
    </section>
  );
}

function LiquidDetail({
  padron,
  base,
  start,
  onClose,
}: {
  padron: string;
  base: Record<string, string>;
  start: string;
  onClose: () => void;
}) {
  const [months, setMonths] = useState(6);
  const metric = 'rate';
  const [outputs, setOutputs] = useState(false);
  const [offset, setOffset] = useState(0);
  const [evidencePeriod, setEvidencePeriod] = useState({ start, end: base.date_to });
  const query = params({ ...base, months });
  const history = useQuery({
    staleTime: Infinity,
    queryKey: ['liquid-history', padron, query.toString()],
    queryFn: ({ signal }) =>
      appApi<LiquidHistory>(
        `/ficha/consumo-liquidos/padrones/${encodeURIComponent(padron)}?${query}`,
        { signal },
      ),
  });
  const evidenceQuery = params({
    ...base,
    date_from: evidencePeriod.start,
    date_to: evidencePeriod.end,
    offset,
    limit: 25,
  });
  const evidence = useQuery({
    staleTime: Infinity,
    queryKey: ['liquid-evidence', padron, evidenceQuery.toString()],
    enabled: outputs,
    queryFn: ({ signal }) =>
      appApi<LiquidOutputs>(
        `/ficha/consumo-liquidos/padrones/${encodeURIComponent(padron)}/salidas?${evidenceQuery}`,
        { signal },
      ),
    placeholderData: keepPreviousData,
  });
  return (
    <Modal
      wide
      open
      title={`Consumo · Padrón ${padron}`}
      description="Últimos 15.000 km al cierre de cada mes · GLN"
      onClose={onClose}
    >
      <div className="liquid-detail">
        <div className="liquid-toolbar">
          <label>
            Histórico
            <select value={months} onChange={(e) => setMonths(Number(e.target.value))}>
              {[3, 6, 12].map((n) => (
                <option key={n} value={n}>
                  {n} meses
                </option>
              ))}
            </select>
          </label>
        </div>
        {history.error && <ErrorBox error={history.error} />}
        {history.isPending && <p role="status">Cargando histórico…</p>}
        {history.data && (
          <>
            <ConsumptionChart history={history.data} metric={metric} unit={base.unit} />
            <div className="liquid-table-scroll">
              <table className="liquid-table">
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
                    return (
                      <tr key={month.date_from}>
                        <td>
                          {month.date_from.slice(0, 7)}
                          {month.partial && <small>Parcial</small>}
                        </td>
                        <td>{date(row.window_start || null)}</td>
                        <td>{num(row.distance_km)}</td>
                        <td title={row.issues.join('; ')}>{num(row.rate_per_15000_km)}</td>
                        <td>{num(row.family_rate.value)}</td>
                        <td>{num(row.fleet_rate.value)}</td>
                        <td>
                          <button
                            type="button"
                            onClick={() => {
                              setEvidencePeriod({
                                start: row.window_start || month.date_from,
                                end: row.window_end || month.date_to,
                              });
                              setOffset(0);
                              setOutputs(true);
                            }}
                          >
                            Ver salidas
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
          onClick={() => {
            setEvidencePeriod({
              start: history.data?.items.at(-1)?.consumption.window_start || start,
              end: base.date_to,
            });
            setOffset(0);
            setOutputs(!outputs);
          }}
        >
          {outputs ? 'Ocultar salidas' : 'Salidas de los últimos 15.000 km'}
        </button>
        {outputs && (
          <section aria-label="Salidas del líquido">
            <h3>
              Salidas · {date(evidencePeriod.start)} – {date(evidencePeriod.end)}
            </h3>
            {evidence.error && <ErrorBox error={evidence.error} />}
            {evidence.isPending && <p role="status">Cargando salidas…</p>}
            {evidence.data && (
              <>
                <div className="liquid-table-scroll">
                  <table className="liquid-table">
                    <thead>
                      <tr>
                        <th>Fecha / OT</th>
                        <th>Código / descripción ERP</th>
                        <th>Cantidad</th>
                      </tr>
                    </thead>
                    <tbody>
                      {evidence.data.items.map((row) => (
                        <tr key={row.source_row}>
                          <td>
                            {date(row.day)}
                            <small>{row.work_order || 'Sin OT'}</small>
                          </td>
                          <td>
                            {row.code}
                            <small>{row.description}</small>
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
                  change={setOffset}
                  disabled={evidence.isPlaceholderData}
                />
              </>
            )}
          </section>
        )}
      </div>
    </Modal>
  );
}

function ConsumptionChart({
  history,
  metric,
  unit,
}: {
  history: LiquidHistory;
  metric: 'rate' | 'quantity';
  unit: string;
}) {
  const series = [
    {
      name: 'Padrón',
      color: 'var(--accent, #bd481f)',
      values: history.items.map((m) =>
        metric === 'rate' ? m.consumption.rate_per_15000_km : m.consumption.quantity,
      ),
    },
    {
      name: 'Familia',
      color: '#31826a',
      values: history.items.map(
        (m) => m.consumption[metric === 'rate' ? 'family_rate' : 'family_quantity'].value,
      ),
    },
    {
      name: 'Flota',
      color: '#637ea5',
      values: history.items.map(
        (m) => m.consumption[metric === 'rate' ? 'fleet_rate' : 'fleet_quantity'].value,
      ),
    },
  ];
  const max = Math.max(
    1,
    ...series.flatMap((s) => s.values.filter((v): v is number => v !== null)),
  );
  const x = (i: number) => 55 + (i * 600) / Math.max(1, history.items.length - 1);
  const y = (value: number) => 190 - (value / max) * 160;
  return (
    <figure className="liquid-chart">
      <figcaption>
        {series.map((s) => (
          <span key={s.name}>
            <i style={{ background: s.color }} />
            {s.name}
          </span>
        ))}
        <small>
          {unit}
          {metric === 'rate' ? ' / 15.000 km' : ''}
        </small>
      </figcaption>
      <svg
        viewBox="0 0 710 230"
        role="img"
        aria-label="Evolución mensual del padrón, su familia y la flota"
      >
        <text x="2" y="30">
          {num(max)}
        </text>
        <text x="25" y="194">
          0
        </text>
        <line x1="55" y1="190" x2="655" y2="190" stroke="currentColor" opacity=".2" />
        {history.items.map((m, i) => (
          <text key={m.date_from} x={x(i)} y="218" textAnchor="middle" fontSize="11">
            {m.date_from.slice(2, 7)}
          </text>
        ))}
        {series.map((s) => (
          <g key={s.name}>
            {s.values.map((v, i) =>
              v === null ? null : (
                <g key={i}>
                  {i > 0 && s.values[i - 1] !== null && (
                    <line
                      x1={x(i - 1)}
                      y1={y(s.values[i - 1]!)}
                      x2={x(i)}
                      y2={y(v)}
                      stroke={s.color}
                      strokeWidth="2"
                    />
                  )}
                  <circle cx={x(i)} cy={y(v)} r="4" fill={s.color}>
                    <title>
                      {s.name}: {num(v)} {unit}
                    </title>
                  </circle>
                </g>
              ),
            )}
          </g>
        ))}
      </svg>
    </figure>
  );
}
