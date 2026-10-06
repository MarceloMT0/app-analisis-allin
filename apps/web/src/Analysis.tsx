import { FilterToolbar } from './FilterToolbar';
import { SummaryStrip } from './Visuals';
import { resolveRoute, useLocation, useViewState } from './navigation';
import { MultiSelectFilter } from './MultiSelectFilter';
import { queryParams } from './queryFilters';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import {
  AlertTriangle,
  BarChart3,
  Boxes,
  BusFront,
  CalendarDays,
  ChevronRight,
  CircleDollarSign,
  Layers3,
  X,
} from 'lucide-react';
import { useMemo, useState } from 'react';
import {
  appApi,
  date,
  number,
  type AnalysisGeneral,
  type AnalysisRankingDimension,
  type AnalysisRankingMetric,
  type RepeatedOutputCase,
  type RepeatedOutputPanel,
} from './api';
import { Empty, ErrorBox } from './ui';
import { AnalysisComponentView } from './AnalysisComponent';
import { HistoricalLifeView } from './HistoricalLife';
import './analysis.css';

const currency = (value: number | null) =>
  value == null
    ? '—'
    : new Intl.NumberFormat('es-PE', {
        style: 'currency',
        currency: 'PEN',
        maximumFractionDigits: 0,
      }).format(value);

function rankingValue(item: AnalysisGeneral['ranking'][number], metric: AnalysisRankingMetric) {
  if (metric === 'cost') return currency(item.estimated_cost);
  return number(metric === 'quantity' ? item.quantity : item.outputs);
}

function rankingNumber(item: AnalysisGeneral['ranking'][number], metric: AnalysisRankingMetric) {
  if (metric === 'cost') return item.estimated_cost ?? 0;
  return metric === 'quantity' ? item.quantity : item.outputs;
}

type EvolutionView = 'bars' | 'line';

function Evolution({
  points,
  view,
}: {
  points: AnalysisGeneral['evolution'];
  view: EvolutionView;
}) {
  const max = Math.max(1, ...points.map((point) => point.outputs));
  if (!points.length) return <Empty title="No hay movimientos en este periodo" />;
  const chartWidth = Math.max(680, points.length * 48);
  if (view === 'line') {
    const paddingX = 26;
    const plotTop = 30;
    const plotHeight = 195;
    const plotBottom = plotTop + plotHeight;
    const usableWidth = chartWidth - paddingX * 2;
    const coordinates = points.map((point, index) => ({
      ...point,
      x:
        paddingX +
        (points.length === 1 ? usableWidth / 2 : (index / (points.length - 1)) * usableWidth),
      y: plotTop + (1 - point.outputs / max) * plotHeight,
    }));
    return (
      <div
        className="analysis-chart-scroll"
        tabIndex={0}
        aria-label="Evolución mensual de salidas como gráfico de líneas"
      >
        <svg
          className="analysis-line-chart"
          width={chartWidth}
          height="285"
          viewBox={`0 0 ${chartWidth} 285`}
          role="img"
          aria-label="Número de salidas clasificadas por mes"
        >
          {[0, 0.25, 0.5, 0.75, 1].map((level) => (
            <line
              className="analysis-line-grid"
              key={level}
              x1={paddingX}
              x2={chartWidth - paddingX}
              y1={plotTop + level * plotHeight}
              y2={plotTop + level * plotHeight}
            />
          ))}
          <polyline
            className="analysis-line-series"
            points={coordinates.map((point) => `${point.x},${point.y}`).join(' ')}
          />
          {coordinates.map((point) => (
            <g key={point.month}>
              <circle className="analysis-line-point" cx={point.x} cy={point.y} r="4" />
              <text className="analysis-line-value" x={point.x} y={Math.max(13, point.y - 10)}>
                {number(point.outputs)}
              </text>
              <text className="analysis-line-month" x={point.x} y={plotBottom + 29}>
                {point.month}
              </text>
            </g>
          ))}
        </svg>
      </div>
    );
  }
  return (
    <div className="analysis-chart-scroll" tabIndex={0} aria-label="Evolución mensual de salidas">
      <div className="analysis-columns" style={{ minWidth: chartWidth }}>
        {points.map((point) => (
          <div className="analysis-column" key={point.month}>
            <span className="analysis-column-value">{number(point.outputs)}</span>
            <div className="analysis-column-track">
              <span style={{ height: `${Math.max(3, (point.outputs / max) * 100)}%` }} />
            </div>
            <small>{point.month}</small>
          </div>
        ))}
      </div>
    </div>
  );
}

function AnalysisGeneralView() {
  const [dateFrom, setDateFrom] = useViewState('dateFrom', '');
  const [dateTo, setDateTo] = useViewState('dateTo', '');
  const [family, setFamily] = useViewState<string[]>('family', []);
  const [system, setSystem] = useViewState<string[]>('system', []);
  const [component, setComponent] = useViewState<string[]>('component', []);
  const [padron, setPadron] = useViewState<string[]>('padron', []);
  const [rankingDimension, setRankingDimension] = useViewState<AnalysisRankingDimension>(
    'rankingDimension',
    'component',
  );
  const [rankingMetric, setRankingMetric] = useViewState<AnalysisRankingMetric>(
    'rankingMetric',
    'outputs',
  );
  const [evolutionView, setEvolutionView] = useViewState<EvolutionView>('evolutionView', 'bars');
  const params = useMemo(() => {
    const value = queryParams({
      ranking_dimension: rankingDimension,
      ranking_metric: rankingMetric,
      date_from: dateFrom,
      date_to: dateTo,
      family: family,
      system: system,
      component: component,
      padron: padron,
    });
    return value.toString();
  }, [component, dateFrom, dateTo, family, padron, rankingDimension, rankingMetric, system]);
  const query = useQuery({
    queryKey: [
      'analysis-general',
      dateFrom,
      dateTo,
      family,
      system,
      component,
      padron,
      rankingDimension,
      rankingMetric,
    ],
    queryFn: ({ signal }) => appApi<AnalysisGeneral>(`/analisis/general?${params}`, { signal }),
    placeholderData: keepPreviousData,
  });
  const data = query.data;

  function clearFilters() {
    setDateFrom('');
    setDateTo('');
    setFamily([]);
    setSystem([]);
    setComponent([]);
    setPadron([]);
  }

  const maxRanking = Math.max(
    1,
    ...(data?.ranking.map((item) => rankingNumber(item, rankingMetric)) ?? []),
  );
  const activeFilters = [
    dateFrom,
    dateTo,
    family.length,
    system.length,
    component.length,
    padron.length,
  ].filter(Boolean).length;

  if (query.error && !data)
    return <ErrorBox error={query.error} retry={() => void query.refetch()} />;
  if (query.isPending || !data) return <Empty title="Preparando el análisis…" />;

  return (
    <section className="analysis-view" aria-label="Análisis general de salidas">
      {query.error && (
        <div className="analysis-inline-error">
          <ErrorBox error={query.error} retry={() => void query.refetch()} />
        </div>
      )}
      <FilterToolbar
        className="analysis-filters"
        additionalSelections={[
          ...(dateFrom
            ? [
                {
                  key: 'dateFrom',
                  label: 'Desde',
                  value: date(dateFrom),
                  remove: () => setDateFrom(''),
                },
              ]
            : []),
          ...(dateTo
            ? [{ key: 'dateTo', label: 'Hasta', value: date(dateTo), remove: () => setDateTo('') }]
            : []),
        ]}
      >
        <label>
          Desde
          <input
            type="date"
            value={dateFrom}
            min={data.options.min_date || undefined}
            max={dateTo || data.options.max_date || undefined}
            onChange={(event) => setDateFrom(event.target.value)}
          />
        </label>
        <label>
          Hasta
          <input
            type="date"
            value={dateTo}
            min={dateFrom || data.options.min_date || undefined}
            max={data.options.max_date || undefined}
            onChange={(event) => setDateTo(event.target.value)}
          />
        </label>
        <MultiSelectFilter
          label="Familia"
          emptyLabel="Todas"
          options={(data.options.families ?? []).map((value) => ({ value: value, label: value }))}
          selected={family}
          onChange={(values) => {
            setFamily(values);
          }}
        />
        <MultiSelectFilter
          label="Sistema"
          emptyLabel="Todos"
          options={(data.options.systems ?? []).map((value) => ({ value: value, label: value }))}
          selected={system}
          onChange={(values) => {
            setSystem(values);
          }}
        />
        <MultiSelectFilter
          label="Componente"
          emptyLabel="Todos"
          options={(data.options.components ?? []).map((value) => ({ value: value, label: value }))}
          selected={component}
          onChange={(values) => {
            setComponent(values);
          }}
        />
        <MultiSelectFilter
          label="Padrón"
          emptyLabel="Todos"
          options={(data.options.padrones ?? []).map((value) => ({ value: value, label: value }))}
          selected={padron}
          onChange={(values) => {
            setPadron(values);
          }}
        />
        <button
          className="text-button analysis-clear"
          onClick={clearFilters}
          disabled={!activeFilters}
        >
          Limpiar{activeFilters ? ` (${activeFilters})` : ''}
        </button>
      </FilterToolbar>

      <div className="analysis-period">
        <CalendarDays size={16} />
        <span>
          {dateFrom || data.options.min_date
            ? date(dateFrom || data.options.min_date)
            : 'Sin inicio'}
          {' — '}
          {dateTo || data.options.max_date ? date(dateTo || data.options.max_date) : 'Sin cierre'}
        </span>
        {query.isPlaceholderData && <small>Actualizando selección…</small>}
      </div>

      <SummaryStrip
        label="Indicadores de salidas"
        items={[
          {
            label: 'Salidas clasificadas',
            icon: BarChart3,
            value: number(data.kpis.outputs),
            hint: 'Movimientos netos utilizados',
          },
          {
            label: 'Cantidad registrada',
            icon: Boxes,
            value: number(data.kpis.quantity),
            hint: 'Suma informativa de unidades distintas',
          },
          {
            label: 'Costo referencial',
            icon: CircleDollarSign,
            value: currency(data.kpis.estimated_cost),
            hint: data.kpis.unpriced_outputs
              ? `${number(data.kpis.unpriced_outputs)} salidas sin precio`
              : 'Todas las salidas tienen precio',
          },
          {
            label: 'Padrones afectados',
            icon: BusFront,
            value: number(data.kpis.affected_vehicles),
            hint: 'Con al menos una salida clasificada',
          },
          {
            label: 'Última salida',
            icon: CalendarDays,
            value: date(data.kpis.latest_movement_date),
            hint: 'Dentro de la selección',
          },
        ]}
      />

      <div className="analysis-coverage" aria-label="Cobertura de la selección">
        <span>
          <BusFront size={16} /> <strong>{number(data.kpis.affected_families)}</strong> familias
        </span>
        <span>
          <Layers3 size={16} /> <strong>{number(data.kpis.affected_systems)}</strong> sistemas
        </span>
        <span>
          <Boxes size={16} /> <strong>{number(data.kpis.affected_components)}</strong> componentes
        </span>
        <span>
          <BarChart3 size={16} /> <strong>{number(data.kpis.erp_codes)}</strong> códigos ERP
        </span>
      </div>

      <div className="analysis-grid">
        <article className="analysis-panel">
          <header>
            <div>
              <h2>Salidas por mes</h2>
              <p>Cómo cambia el número de salidas clasificadas en el tiempo.</p>
            </div>
            <div className="analysis-chart-switch" role="group" aria-label="Tipo de gráfico">
              <button
                type="button"
                aria-pressed={evolutionView === 'bars'}
                onClick={() => setEvolutionView('bars')}
              >
                Barras
              </button>
              <button
                type="button"
                aria-pressed={evolutionView === 'line'}
                onClick={() => setEvolutionView('line')}
              >
                Línea
              </button>
            </div>
          </header>
          <Evolution points={data.evolution} view={evolutionView} />
        </article>

        <article className="analysis-panel ranking-panel">
          <header>
            <div>
              <h2>Dónde se concentran</h2>
              <p>Los diez grupos con mayor impacto en la selección.</p>
            </div>
            <div className="analysis-ranking-controls">
              <label>
                Agrupar
                <select
                  value={rankingDimension}
                  onChange={(event) =>
                    setRankingDimension(event.target.value as AnalysisRankingDimension)
                  }
                >
                  {data.ranking_dimensions.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Medir por
                <select
                  value={rankingMetric}
                  onChange={(event) =>
                    setRankingMetric(event.target.value as AnalysisRankingMetric)
                  }
                >
                  {data.ranking_metrics.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          </header>
          {data.ranking.length ? (
            <ol className="analysis-ranking">
              {data.ranking.map((item) => (
                <li key={item.label}>
                  <div>
                    <span className="analysis-rank-label">{item.label}</span>
                    <strong>{rankingValue(item, rankingMetric)}</strong>
                  </div>
                  <div className="analysis-rank-track">
                    <span
                      style={{
                        width: `${Math.max(2, (rankingNumber(item, rankingMetric) / maxRanking) * 100)}%`,
                      }}
                    />
                  </div>
                  <small>
                    {number(item.outputs)} salidas · {number(item.affected_vehicles)} padrones
                  </small>
                </li>
              ))}
            </ol>
          ) : (
            <Empty title="No hay resultados para ordenar" />
          )}
        </article>
      </div>

      <footer className="analysis-source-note">
        <CircleDollarSign size={16} />
        <span>
          Los costos son estimados con el precio referencial disponible; no representan el costo
          contable de la OT.
        </span>
      </footer>
    </section>
  );
}

const repeatedTypeLabels: Record<string, string> = {
  REPEATED: 'Salida repetida',
  CLOSE_OUTPUT: 'Salida cercana',
  QUOTA_EXCEEDED: 'Cupo excedido',
  LIQUID_OVERUSE: 'Líquido sobre lo habitual',
  REVIEW: 'Revisar datos',
  MULTIPLE_CODES: 'Múltiples códigos',
  CONDITION_UNRESOLVED: 'Condición no resuelta',
};

function RepeatedCaseDetail({ item, close }: { item: RepeatedOutputCase; close: () => void }) {
  return (
    <div className="analysis-case-backdrop" role="presentation" onMouseDown={close}>
      <section
        className="analysis-case-detail"
        role="dialog"
        aria-modal="true"
        aria-label={`Detalle ${item.component}`}
        onMouseDown={(event) => event.stopPropagation()}
      >
        <header>
          <div>
            <small>{repeatedTypeLabels[item.case_type] || item.case_type}</small>
            <h2>
              Padrón {item.padron} · {item.component}
            </h2>
            <p>
              {item.family} · {item.system}
            </p>
            {item.case_type === 'REPEATED' && <p>Código señalado: {item.codes.join(' / ')}</p>}
          </div>
          <button className="icon-button" onClick={close} aria-label="Cerrar">
            <X />
          </button>
        </header>
        <div className="analysis-case-metrics">
          <span>
            <small>Periodo</small>
            <strong>
              {date(item.start_date)} — {date(item.end_date)}
            </strong>
          </span>
          <span>
            <small>Total</small>
            <strong>
              {number(item.quantity_total)} {item.unit}
            </strong>
          </span>
          {item.effective_limit != null && (
            <span>
              <small>Límite aplicado</small>
              <strong>
                {number(item.effective_limit)} {item.unit}
              </strong>
            </span>
          )}
          {item.usage_percent != null && (
            <span>
              <small>Uso del cupo</small>
              <strong>{number(item.usage_percent)} %</strong>
            </span>
          )}
          {item.life_percent != null && (
            <span>
              <small>Vida lograda</small>
              <strong>{number(item.life_percent)} %</strong>
            </span>
          )}
          {item.median_quantity != null && (
            <span>
              <small>Mediana habitual</small>
              <strong>
                {number(item.median_quantity)} {item.unit}
              </strong>
            </span>
          )}
        </div>
        {!!item.issues.length && (
          <div className="analysis-case-issues">
            <AlertTriangle size={18} /> <span>{item.issues.join(' ')}</span>
          </div>
        )}
        <div className="analysis-event-list">
          <div className="analysis-event-head">
            <span>Fecha / km</span>
            <span>OT</span>
            <span>Código y descripción ERP</span>
            <span>Cantidad</span>
          </div>
          {item.events.map((event, index) => (
            <div className="analysis-event-row" key={`${event.date}-${event.work_order}-${index}`}>
              <span>
                <strong>{date(event.date)}</strong>
                <small>{number(event.odometer_km)} km</small>
              </span>
              <span>{event.work_order || '—'}</span>
              <span>
                <strong>{event.codes.join(' / ') || '—'}</strong>
                <small>{event.descriptions.join(' / ') || 'Sin descripción ERP'}</small>
              </span>
              <span>
                <strong>
                  {number(event.quantity)} {event.unit}
                </strong>
              </span>
            </div>
          ))}
        </div>
        {item.effective_limit != null && (
          <footer>
            {item.case_type === 'LIQUID_OVERUSE'
              ? `Referencia ${item.median_scope === 'fleet' ? 'de flota' : 'familiar'}: ${number(item.median_quantity)} ${item.unit}`
              : `Cupo base: ${number(item.quota_quantity)} ${item.unit}`}{' '}
            · Tolerancia: {number(item.tolerance_percent)} % · Ventana: {number(item.window_km)} km
          </footer>
        )}
      </section>
    </div>
  );
}

function RepeatedOutputsView() {
  const [family, setFamily] = useViewState<string[]>('family', []);
  const [component, setComponent] = useViewState<string[]>('component', []);
  const [padron, setPadron] = useViewState<string[]>('padron', []);
  const [caseType, setCaseType] = useViewState<string[]>('caseType', []);
  const [severity, setSeverity] = useViewState<string[]>('severity', []);
  const [offset, setOffset] = useViewState('offset', 0);
  const [selected, setSelected] = useState<RepeatedOutputCase | null>(null);
  const params = queryParams({ offset: String(offset), limit: '30' });
  queryParams(
    Object.fromEntries([
      ['family', family],
      ['component', component],
      ['padron', padron],
      ['case_type', caseType],
      ['severity', severity],
    ]),
  ).forEach((value, key) => params.append(key, value));
  const query = useQuery({
    queryKey: ['analysis-repeated', family, component, padron, caseType, severity, offset],
    queryFn: ({ signal }) =>
      appApi<RepeatedOutputPanel>(`/analisis/salidas-repetidas?${params}`, { signal }),
    placeholderData: keepPreviousData,
  });
  const data = query.data;
  if (query.error && !data)
    return <ErrorBox error={query.error} retry={() => void query.refetch()} />;
  if (query.isPending || !data) return <Empty title="Calculando salidas repetidas…" />;
  const reviewCount =
    (data.counts.REVIEW || 0) +
    (data.counts.MULTIPLE_CODES || 0) +
    (data.counts.CONDITION_UNRESOLVED || 0);
  return (
    <section className="analysis-view repeated-output-view">
      <SummaryStrip
        label="Resumen de salidas repetidas"
        items={[
          { label: 'Salidas repetidas', icon: Layers3, value: number(data.counts.REPEATED || 0) },
          { label: 'Cupos excedidos', icon: Boxes, value: number(data.counts.QUOTA_EXCEEDED || 0) },
          {
            label: 'Líquidos sobre lo habitual',
            icon: BarChart3,
            value: number(data.counts.LIQUID_OVERUSE || 0),
          },
          {
            label: 'Salidas cercanas',
            icon: CalendarDays,
            value: number(data.counts.CLOSE_OUTPUT || 0),
          },
          {
            label: 'Requieren revisión',
            icon: AlertTriangle,
            value: number(reviewCount),
            tone: 'attention',
          },
        ]}
      />
      <FilterToolbar className="analysis-filters repeated-filters">
        <MultiSelectFilter
          label="Familia"
          emptyLabel="Todas"
          options={(data.families ?? []).map((value) => ({ value, label: value }))}
          selected={family}
          onChange={(values) => {
            setFamily(values);
            setOffset(0);
          }}
        />
        <MultiSelectFilter
          label="Componente"
          emptyLabel="Todos"
          options={(data.components ?? []).map((value) => ({ value, label: value }))}
          selected={component}
          onChange={(values) => {
            setComponent(values);
            setOffset(0);
          }}
        />
        <MultiSelectFilter
          label="Padrón"
          emptyLabel="Todos"
          options={(data.padrones ?? []).map((value) => ({ value, label: value }))}
          selected={padron}
          onChange={(values) => {
            setPadron(values);
            setOffset(0);
          }}
        />
        <MultiSelectFilter
          label="Resultado"
          emptyLabel="Todos"
          options={data.case_types}
          selected={caseType}
          onChange={(values) => {
            setCaseType(values);
            setOffset(0);
          }}
        />
        <MultiSelectFilter
          label="Prioridad"
          emptyLabel="Todas"
          options={data.severities}
          selected={severity}
          onChange={(values) => {
            setSeverity(values);
            setOffset(0);
          }}
        />
        <button
          className="text-button analysis-clear"
          onClick={() => {
            setFamily([]);
            setComponent([]);
            setPadron([]);
            setCaseType([]);
            setSeverity([]);
            setOffset(0);
          }}
        >
          Limpiar
        </button>
      </FilterToolbar>
      <div className="repeated-case-list">
        {data.items.map((item) => (
          <button key={item.id} className="repeated-case-row" onClick={() => setSelected(item)}>
            <span className={`repeated-severity ${item.severity}`} />
            <span>
              <strong>Padrón {item.padron}</strong>
              <small>{item.family}</small>
            </span>
            <span>
              <strong>{item.component}</strong>
              <small>{item.system}</small>
            </span>
            <span>
              <strong>{repeatedTypeLabels[item.case_type] || item.case_type}</strong>
              <small>
                {item.event_count} eventos · {date(item.start_date)} — {date(item.end_date)}
                {item.case_type === 'REPEATED' && ` · Código ${item.codes.join(' / ')}`}
              </small>
            </span>
            <span className="repeated-result">
              <strong>
                {item.usage_percent != null
                  ? `${number(item.usage_percent)} %`
                  : item.life_percent != null
                    ? `${number(item.life_percent)} % vida`
                    : `${number(item.quantity_total)} ${item.unit}`}
              </strong>
              <small>
                {item.excess_quantity != null
                  ? `Exceso ${number(item.excess_quantity)} ${item.unit}`
                  : item.incomplete
                    ? 'Datos por revisar'
                    : 'Ver detalle'}
              </small>
            </span>
            <ChevronRight size={18} />
          </button>
        ))}
        {!data.items.length && <Empty title="No hay casos con estos filtros" />}
      </div>
      <div className="repeated-pagination">
        <span>
          {data.total
            ? `${offset + 1}–${Math.min(offset + 30, data.total)} de ${number(data.total)}`
            : '0 resultados'}
        </span>
        <div>
          <button
            className="button secondary"
            disabled={!offset}
            onClick={() => setOffset(Math.max(0, offset - 30))}
          >
            Anterior
          </button>
          <button
            className="button secondary"
            disabled={offset + 30 >= data.total}
            onClick={() => setOffset(offset + 30)}
          >
            Siguiente
          </button>
        </div>
      </div>
      <footer className="analysis-source-note">
        <AlertTriangle size={16} />
        <span>
          Las piezas ordinarias se comparan por 20 días o 75 % de vida. Los conjuntos usan su cupo y
          los líquidos una referencia de otros buses.
        </span>
      </footer>
      {selected && <RepeatedCaseDetail item={selected} close={() => setSelected(null)} />}
    </section>
  );
}

export function Analysis() {
  const view = resolveRoute(useLocation()).view?.[0];
  return (
    <div className="analysis-module">
      {view === 'resumen' && <AnalysisGeneralView />}
      {view === 'por-componente' && <AnalysisComponentView />}
      {view === 'vida-historica' && <HistoricalLifeView />}
      {view === 'salidas-repetidas' && <RepeatedOutputsView />}
    </div>
  );
}
