import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { AlertTriangle, BusFront, ChevronRight, Gauge, History } from 'lucide-react';
import { useState } from 'react';
import { appApi, date, number } from './api';
import { FilterToolbar } from './FilterToolbar';
import type {
  HistoricalCondition,
  HistoricalGrouping,
  HistoricalIntervals,
  HistoricalLifePanel,
  HistoricalQuantityRate,
  HistoricalSummary,
} from './historicalLifeApi';
import { clearViewState, navigate, useViewState } from './navigation';
import { queryParams } from './queryFilters';
import { Empty, ErrorBox, Modal } from './ui';
import { SummaryStrip } from './Visuals';
import './historicalLife.css';

const conditionLabels: Record<HistoricalCondition, string> = {
  GLOBAL: 'Global',
  NUEVO: 'Nuevo',
  REPARADO: 'Reparado',
  GENERAL: 'Mixto',
  'NO RESUELTA': 'No resuelta',
};
const km = (value: number | null) => (value == null ? '—' : `${number(value)} km`);
const quantityNumber = new Intl.NumberFormat('en-US', { maximumFractionDigits: 6 });
const quantityRate = (rate: HistoricalQuantityRate) =>
  rate.rate_per_15000_km == null
    ? 'Historial insuficiente'
    : `${quantityNumber.format(rate.rate_per_15000_km)} ${rate.unit}/15.000 km`;

function QuantityRates({ summary, minimum }: { summary: HistoricalSummary; minimum: number }) {
  return (
    <article className="analysis-panel historical-quantity-panel">
      <header>
        <div>
          <h2>Salida de líquido por recorrido</h2>
          <p>
            Cantidad total ÷ kilómetros válidos × 15.000. Las unidades se calculan por separado.
          </p>
        </div>
      </header>
      {summary.quantity_rates?.length ? (
        <div className="historical-quantity-grid">
          {summary.quantity_rates.map((rate) => (
            <div className="historical-quantity-card" key={rate.unit}>
              <span className="eyebrow">{rate.unit} POR CADA 15.000 KM</span>
              <strong>{quantityRate(rate)}</strong>
              <span>
                {quantityNumber.format(rate.total_quantity)} {rate.unit} ·{' '}
                {km(rate.total_distance_km)}
              </span>
              <small>
                {number(rate.intervals)} intervalos · {number(rate.affected_vehicles)} buses ·
                mínimo {minimum}
              </small>
            </div>
          ))}
        </div>
      ) : (
        <Empty title="Sin cantidades y unidades válidas para calcular la tasa" />
      )}
      <p className="historical-footnote">
        Se suma la cantidad neta de la primera salida de cada intervalo y el recorrido hasta la
        siguiente. Incluye cambios y rellenos; el último evento abierto no cuenta. Es salida de
        almacén por recorrido, no consumo real del motor.
        {summary.quantity_missing_intervals > 0 &&
          ` ${number(summary.quantity_missing_intervals)} intervalos válidos tienen cantidades o unidades incompletas; esas cantidades no entran en la tasa.`}
      </p>
    </article>
  );
}
function frequency(summary: HistoricalSummary) {
  return summary.frequency_min_km === summary.frequency_max_km
    ? km(summary.frequency_min_km)
    : `${number(summary.frequency_min_km)}–${number(summary.frequency_max_km)} km`;
}

function Pagination({
  total,
  offset,
  limit,
  change,
}: {
  total: number;
  offset: number;
  limit: number;
  change: (offset: number) => void;
}) {
  return (
    <div className="repeated-pagination">
      <span>
        {total
          ? `${offset + 1}–${Math.min(offset + limit, total)} de ${number(total)}`
          : '0 resultados'}
      </span>
      <div>
        <button
          className="button secondary"
          disabled={offset === 0}
          onClick={() => change(Math.max(0, offset - limit))}
        >
          Anterior
        </button>
        <button
          className="button secondary"
          disabled={offset + limit >= total}
          onClick={() => change(offset + limit)}
        >
          Siguiente
        </button>
      </div>
    </div>
  );
}

function IntervalDetail({
  panel,
  scope,
  close,
}: {
  panel: HistoricalLifePanel;
  scope: HistoricalSummary;
  close: () => void;
}) {
  const [offset, setOffset] = useState(0);
  const [status, setStatus] = useState(scope.valid_intervals ? 'valid' : 'excluded');
  const params = queryParams({
    calculation_id: panel.calculation_id,
    component: panel.component,
    system: panel.system,
    family: scope.family,
    code: scope.code,
    condition: scope.condition,
    offset: String(offset),
    valid: status === 'all' ? '' : String(status === 'valid'),
  });
  const query = useQuery({
    queryKey: ['historical-intervals', params.toString()],
    queryFn: ({ signal }) =>
      appApi<HistoricalIntervals>(`/analisis/vida-historica/intervalos?${params}`, { signal }),
    placeholderData: keepPreviousData,
  });
  const data = query.data;
  return (
    <Modal
      title={`Intervalos · ${panel.component}`}
      description={`${scope.family || 'Toda la flota'} · ${scope.code || 'Todos los códigos'} · ${conditionLabels[scope.condition]}`}
      open
      onClose={close}
      wide
    >
      <div className="historical-detail-summary">
        <span>
          <small>
            {scope.metric_kind === 'output_interval' ? 'Intervalo mediano' : 'Vida mediana'}
          </small>
          <strong>{km(scope.median_km)}</strong>
        </span>
        <span>
          <small>Muestra</small>
          <strong>
            {number(scope.valid_intervals)} intervalos · {number(scope.affected_vehicles)} padrones
          </strong>
        </span>
        <span>
          <small>Rango central (25–75 %)</small>
          <strong>
            {scope.p25_km == null ? '—' : `${number(scope.p25_km)}–${number(scope.p75_km)} km`}
          </strong>
        </span>
      </div>
      <label className="historical-status-filter">
        Mostrar
        <select
          value={status}
          onChange={(event) => {
            setStatus(event.target.value);
            setOffset(0);
          }}
        >
          <option value="valid">Intervalos válidos</option>
          <option value="excluded">Intervalos excluidos</option>
          <option value="all">Todos los intervalos</option>
        </select>
      </label>
      {query.error && <ErrorBox error={query.error} retry={() => void query.refetch()} />}
      {query.isPending && <Empty title="Preparando intervalos…" />}
      {data && (
        <>
          <div aria-busy={query.isFetching} className="historical-table-scroll">
            <table className="historical-table historical-evidence-table">
              <caption className="sr-only">Evidencia de intervalos históricos</caption>
              <thead>
                <tr>
                  <th>Padrón / familia</th>
                  <th>Primera salida</th>
                  <th>Siguiente salida</th>
                  <th>Recorrido</th>
                  <th>Resultado</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((item) => (
                  <tr key={item.id}>
                    <td>
                      <strong>{item.padron}</strong>
                      <small>
                        {item.family} · {conditionLabels[item.condition]}
                      </small>
                    </td>
                    <td>
                      <strong>{date(item.start_date)}</strong>
                      <small>
                        {km(item.start_km)} · OT {item.start_work_order || '—'}
                      </small>
                      <span>{item.start_codes.join(' / ') || 'Sin código único'}</span>
                      <small>{item.start_description}</small>
                      {item.quantity_applicable && (
                        <small className="historical-output-quantity">
                          Cantidad neta:{' '}
                          {item.start_quantities?.length
                            ? item.start_quantities
                                .map(
                                  (quantity) =>
                                    `${quantityNumber.format(quantity.quantity)} ${quantity.unit || '(sin unidad)'}${quantity.issue ? ` (${quantity.issue})` : ''}`,
                                )
                                .join(' · ')
                            : 'Sin cantidad/unidad'}
                        </small>
                      )}
                    </td>
                    <td>
                      <strong>{date(item.end_date)}</strong>
                      <small>
                        {km(item.end_km)} · OT {item.end_work_order || '—'}
                      </small>
                      <span>{item.end_codes.join(' / ')}</span>
                      <small>{item.end_description}</small>
                    </td>
                    <td className="historical-numeric">{km(item.distance_km)}</td>
                    <td>
                      {item.valid ? (
                        <span className="badge green">Válido</span>
                      ) : (
                        <span className="historical-issue">{item.issue}</span>
                      )}
                      <small>{item.event_resolution}</small>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {!data.items.length && (
            <Empty
              title={
                status === 'excluded'
                  ? 'No hay intervalos excluidos'
                  : 'No hay intervalos para esta selección'
              }
            />
          )}
          <Pagination
            total={data.total}
            offset={data.offset}
            limit={data.limit}
            change={setOffset}
          />
        </>
      )}
      <p className="historical-footnote">
        El recorrido pertenece al código y condición de la primera salida. Las salidas ERP son
        evidencia de movimientos; no confirman la instalación física.
        {scope.metric_kind === 'output_interval' &&
          ' Para la tasa se usa la cantidad neta de esa primera salida y este recorrido; cada unidad se calcula por separado.'}
      </p>
    </Modal>
  );
}

export function HistoricalLifeView() {
  const [component] = useViewState('component', '');
  const [system] = useViewState('system', '');
  const [family, setFamily] = useViewState('family', '');
  const [code, setCode] = useViewState('code', '');
  const [savedCondition, setCondition] = useViewState<HistoricalCondition>('condition', 'GLOBAL');
  const condition = ['GLOBAL', 'NUEVO', 'REPARADO'].includes(savedCondition)
    ? savedCondition
    : 'GLOBAL';
  const [groupBy, setGroupBy] = useViewState<HistoricalGrouping>('groupBy', 'family');
  const [offset, setOffset] = useViewState('offset', 0);
  const [detail, setDetail] = useState<{
    panel: HistoricalLifePanel;
    scope: HistoricalSummary;
  } | null>(null);
  const params = queryParams({
    component,
    system,
    family,
    code,
    condition,
    group_by: groupBy,
    offset: String(offset),
  }).toString();
  const query = useQuery({
    queryKey: ['historical-life', params],
    queryFn: ({ signal }) =>
      appApi<HistoricalLifePanel>(`/analisis/vida-historica?${params}`, { signal }),
    placeholderData: keepPreviousData,
  });
  const data = query.data;
  if (query.error && !data)
    return <ErrorBox error={query.error} retry={() => void query.refetch()} />;
  if (!data) return <Empty title="Preparando vida histórica…" />;
  const open = (scope: HistoricalSummary) => {
    if (!query.isPlaceholderData) setDetail({ panel: data, scope });
  };
  const referenceHint = data.summary.missing_references
    ? `${number(data.summary.missing_references)} referencias sin frecuencia`
    : 'Referencia vigente de la selección';
  const maxBar = Math.max(1, ...data.comparisons.map((item) => item.median_km ?? 0));
  const outputInterval = data.summary.metric_kind === 'output_interval';
  return (
    <section
      className="analysis-view historical-life-view"
      aria-label="Vida histórica de componentes"
    >
      {query.error && <ErrorBox error={query.error} retry={() => void query.refetch()} />}
      <div className="component-analysis-picker">
        <div>
          <span className="eyebrow">VIDA HISTÓRICA</span>
          <h2>{data.component || 'Selecciona un componente'}</h2>
          <p>{data.system || 'Compara la vida observada por condición, familia y código.'}</p>
        </div>
        <label>
          Componente controlado
          <select
            value={component && system ? `${component}\u001f${system}` : ''}
            onChange={(event) => {
              const [c = '', s = ''] = event.target.value.split('\u001f');
              setDetail(null);
              navigate(
                `/app/analisis/vida-historica?${queryParams({ component: c, system: s })}`,
                false,
                true,
              );
            }}
          >
            <option value="">Seleccionar…</option>
            {data.component_options.map((option) => (
              <option
                key={`${option.component}\u001f${option.system}`}
                value={`${option.component}\u001f${option.system}`}
              >
                {option.component} · {option.system}
              </option>
            ))}
          </select>
        </label>
      </div>
      {data.selection_required ? (
        <Empty title="Elige un componente para comenzar">
          El historial mantiene separados los componentes de sistemas distintos.
        </Empty>
      ) : (
        <>
          <FilterToolbar
            className="analysis-filters historical-filters"
            additionalSelections={[
              ...(family
                ? [{ key: 'family', label: 'Familia', value: family, remove: () => setFamily('') }]
                : []),
              ...(code
                ? [{ key: 'code', label: 'Código', value: code, remove: () => setCode('') }]
                : []),
              ...(condition !== 'GLOBAL'
                ? [
                    {
                      key: 'condition',
                      label: 'Condición',
                      value: conditionLabels[condition],
                      remove: () => setCondition('GLOBAL'),
                    },
                  ]
                : []),
            ]}
          >
            <label>
              Condición
              <select
                value={condition}
                onChange={(event) => setCondition(event.target.value as HistoricalCondition)}
              >
                <option value="GLOBAL">Global · todas las condiciones</option>
                <option value="NUEVO">Nuevo</option>
                <option value="REPARADO">Reparado</option>
              </select>
            </label>
            <label>
              Familia
              <select value={family} onChange={(event) => setFamily(event.target.value)}>
                <option value="">Toda la flota</option>
                {data.families.map((value) => (
                  <option key={value}>{value}</option>
                ))}
              </select>
            </label>
            <label>
              Código ERP
              <select value={code} onChange={(event) => setCode(event.target.value)}>
                <option value="">Todos los códigos</option>
                {data.codes.map((value) => (
                  <option key={value}>{value}</option>
                ))}
              </select>
            </label>
            <label>
              Desglosar por
              <select
                value={groupBy}
                onChange={(event) => setGroupBy(event.target.value as HistoricalGrouping)}
              >
                <option value="family_code">Familia y código</option>
                <option value="family">Familia</option>
                <option value="code">Código</option>
              </select>
            </label>
            <button
              className="text-button"
              disabled={!family && !code && condition === 'GLOBAL' && !offset}
              onClick={() => clearViewState(['family', 'code', 'condition', 'offset'])}
            >
              Limpiar
            </button>
          </FilterToolbar>
          <div className="analysis-period">
            <History size={16} />
            <span>
              Historial hasta {date(data.cutoff_date)} · {family || 'Toda la flota'}
            </span>
            {query.isPlaceholderData && <small>Actualizando selección…</small>}
          </div>
          <p className="historical-classification-note">
            .R y .U se consideran reparados; los demás códigos, nuevos. En una salida con varios
            códigos, basta una pieza reparada para clasificar el conjunto como Reparado.
          </p>
          {outputInterval && (
            <p className="historical-classification-note">
              Intervalo histórico entre salidas: kilómetros recorridos entre dos salidas
              consecutivas del mismo componente para un bus. En líquidos incluye cambios y rellenos;
              no mide cuánto dura el líquido ni cuánto se consume.
            </p>
          )}
          <SummaryStrip
            label="Resumen de vida histórica"
            items={[
              {
                label: outputInterval
                  ? 'Intervalo histórico entre salidas · mediana'
                  : 'Vida histórica · mediana',
                value:
                  data.summary.median_km == null
                    ? 'Historial insuficiente'
                    : km(data.summary.median_km),
                hint: `${number(data.summary.valid_intervals)} intervalos válidos · mínimo ${data.minimum_intervals}`,
                icon: History,
              },
              {
                label: 'Frecuencia vigente',
                value: frequency(data.summary),
                hint: referenceHint,
                icon: Gauge,
              },
              {
                label: 'Padrones con evidencia',
                value: number(data.summary.affected_vehicles),
                hint: `${number(data.summary.excluded_intervals)} intervalos excluidos`,
                icon: BusFront,
                onClick: () => open(data.summary),
              },
            ]}
          />
          {outputInterval && (
            <QuantityRates summary={data.summary} minimum={data.minimum_intervals} />
          )}
          {groupBy !== 'family' && data.summary.unattributed_intervals > 0 && (
            <div className="historical-attribution-note">
              <AlertTriangle size={16} />
              <span>
                {number(data.summary.unattributed_intervals)} intervalos con varios códigos se
                incluyen en el global. Agrupa por familia para consultarlos sin atribuirlos a un
                código.
              </span>
            </div>
          )}
          <article className="analysis-panel">
            <header>
              <div>
                <h2>
                  {outputInterval ? 'Intervalo por' : 'Vida por'}{' '}
                  {groupBy === 'family'
                    ? 'familia'
                    : groupBy === 'code'
                      ? 'código'
                      : 'familia y código'}
                </h2>
                <p>Selecciona una fila para consultar las OT y los recorridos que la sustentan.</p>
              </div>
              <button
                className="button secondary"
                disabled={query.isPlaceholderData}
                onClick={() => open(data.summary)}
              >
                Ver todos los intervalos
              </button>
            </header>
            <div className="historical-table-scroll" aria-busy={query.isFetching}>
              <table className="historical-table">
                <caption className="sr-only">Comparación de vida histórica</caption>
                <thead>
                  <tr>
                    <th>Familia</th>
                    <th>Condición</th>
                    <th>Código ERP</th>
                    <th className="historical-numeric">
                      {outputInterval ? 'Intervalo mediano' : 'Vida mediana'}
                    </th>
                    <th className="historical-numeric">Intervalos / padrones</th>
                    <th className="historical-numeric">Frecuencia vigente</th>
                    {outputInterval && <th className="historical-numeric">Salida / 15.000 km</th>}
                    <th>Detalle</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((item) => (
                    <tr
                      key={`${item.family}\u001f${item.code}\u001f${item.condition}`}
                      onClick={() => open(item)}
                    >
                      <td>{item.family || 'Toda la flota'}</td>
                      <td>{conditionLabels[item.condition]}</td>
                      <td>{item.code || 'Todos los códigos'}</td>
                      <td className="historical-numeric">
                        <strong>{km(item.median_km)}</strong>
                        {item.median_km == null && <small>Historial insuficiente</small>}
                      </td>
                      <td className="historical-numeric">
                        <strong>
                          {number(item.valid_intervals)} / {number(item.affected_vehicles)}
                        </strong>
                        {item.excluded_intervals > 0 && (
                          <small>{number(item.excluded_intervals)} excluidos</small>
                        )}
                      </td>
                      <td className="historical-numeric">
                        {frequency(item)}
                        {item.missing_references > 0 && <small>Referencia incompleta</small>}
                      </td>
                      {outputInterval && (
                        <td className="historical-numeric">
                          {item.quantity_rates?.length
                            ? item.quantity_rates.map((rate) => (
                                <div key={rate.unit}>
                                  <strong>
                                    {rate.rate_per_15000_km == null
                                      ? `${rate.unit} · Historial insuficiente`
                                      : quantityRate(rate)}
                                  </strong>
                                  <small>
                                    {number(rate.intervals)} intervalos ·{' '}
                                    {number(rate.affected_vehicles)} buses
                                  </small>
                                </div>
                              ))
                            : '—'}
                          {item.quantity_missing_intervals > 0 && (
                            <small>
                              {number(item.quantity_missing_intervals)} con cantidad/unidad
                              incompleta
                            </small>
                          )}
                        </td>
                      )}
                      <td>
                        <button
                          className="text-button historical-detail-button"
                          disabled={query.isPlaceholderData}
                          aria-label={`Ver intervalos ${item.family || 'flota'} ${item.code || 'todos los códigos'} ${conditionLabels[item.condition]}`}
                          onClick={(event) => {
                            event.stopPropagation();
                            open(item);
                          }}
                        >
                          Intervalos <ChevronRight size={16} />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {!data.items.length && (
              <Empty title="No hay grupos para estos filtros">
                Prueba agrupar por familia para incluir eventos sin código único.
              </Empty>
            )}
            <Pagination
              total={data.total}
              offset={data.offset}
              limit={data.limit}
              change={setOffset}
            />
          </article>
          <article className="analysis-panel historical-comparison">
            <header>
              <div>
                <h2>Comparación por condición</h2>
                <p>
                  {family || 'Toda la flota'} · {code || 'Todos los códigos'} · mediana en
                  kilómetros
                </p>
              </div>
            </header>
            <div className="historical-bars">
              {data.comparisons.map((item) => (
                <div className="historical-bar-row" key={item.condition}>
                  <span>{conditionLabels[item.condition]}</span>
                  <div className="historical-bar-track">
                    <span
                      className={`historical-bar-fill condition-${item.condition.toLowerCase()}`}
                      style={{ width: `${((item.median_km ?? 0) / maxBar) * 100}%` }}
                    />
                  </div>
                  <strong>{km(item.median_km)}</strong>
                  <small>{item.valid_intervals} intervalos</small>
                </div>
              ))}
            </div>
          </article>
          <footer className="analysis-source-note">
            <History size={16} />
            <span>
              Recorridos observados entre salidas ERP, sin confirmación física de instalación. La
              mediana usa intervalos completos y no modifica la frecuencia vigente. Los líquidos
              incluyen rellenos y se muestran como intervalo entre salidas. Los conjuntos sin
              identificación individual quedan excluidos.
            </span>
          </footer>
        </>
      )}
      {detail && (
        <IntervalDetail
          key={`${detail.panel.calculation_id}-${detail.scope.family}-${detail.scope.code}-${detail.scope.condition}`}
          panel={detail.panel}
          scope={detail.scope}
          close={() => setDetail(null)}
        />
      )}
    </section>
  );
}
