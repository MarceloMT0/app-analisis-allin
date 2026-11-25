import { kilometers } from './distanceFormat';
import { SiteFilter, SiteLabels } from './SiteFilter';
import { useEffect, useRef, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  BusFront,
  ChevronRight,
  Gauge,
  History,
  Layers,
  RefreshCw,
  SlidersHorizontal,
  Sparkles,
  Tag,
  Wrench,
} from 'lucide-react';
import { appApi, date, number } from './api';
import { navigate, useLocation } from './navigation';
import { historicalLifeTitle } from './reorganization';
import { queryParams, sameReadScope } from './queryFilters';
import type {
  HistoricalCondition,
  HistoricalGrouping,
  HistoricalInterval,
  HistoricalIntervals,
  HistoricalLifePanel,
  HistoricalSummary,
} from './historicalLifeApi';
import { HistoricalPicker } from './HistoricalPicker';
import { QuantityRates } from './HistoricalLife';
import { FilterToolbar } from './FilterToolbar';
import { Empty, ErrorBox, Modal } from './ui';
import { usePublicationState } from './publicationState';
import { PartsLink, safePartsReturn } from './FleetPartsNavigation';
import './styles/fleet-historical.css';

const labels: Record<HistoricalCondition, string> = {
  GLOBAL: 'Todas',
  NUEVO: 'Nuevo',
  REPARADO: 'Reparado',
  GENERAL: 'Mixto',
  'NO RESUELTA': 'No resuelta',
};
const km = (value: number | null) => (value == null ? '—' : `${kilometers(value)} km`);
const offsetOf = (raw: string | null) =>
  Number.isFinite(Number(raw)) ? Math.max(0, Math.floor(Number(raw))) : 0;
const frequency = (item: HistoricalSummary) =>
  item.frequency_min_km == null || item.frequency_max_km == null
    ? 'Sin frecuencia definida'
    : item.frequency_min_km === item.frequency_max_km
      ? km(item.frequency_min_km)
      : `${kilometers(item.frequency_min_km)}–${kilometers(item.frequency_max_km)} km`;
const scopeKey = (item: HistoricalSummary) =>
  JSON.stringify([item.family, item.code, item.condition]);
type Patch = Record<string, string | string[] | null>;

function historyRequest(
  values: Record<string, string | string[]> & { component: string; system: string },
) {
  const params = queryParams(values);
  if (values.component && !values.system) params.set('system', '');
  return params.toString();
}

function Pager({
  total,
  offset,
  limit,
  busy,
  onChange,
  label,
}: {
  total: number;
  offset: number;
  limit: number;
  busy: boolean;
  onChange: (value: number) => void;
  label: string;
}) {
  return (
    <nav className="pagination" aria-label={label}>
      <span>
        {total && offset < total
          ? `${offset + 1}–${Math.min(offset + limit, total)} de ${number(total)}`
          : '0 resultados'}
      </span>
      {(total > limit || offset > 0) && (
        <div>
          <button
            className="button secondary"
            disabled={!offset || busy}
            onClick={() => onChange(Math.max(0, offset - limit))}
          >
            Anterior
          </button>
          <button
            className="button secondary"
            disabled={offset + limit >= total || busy}
            onClick={() => onChange(offset + limit)}
          >
            Siguiente
          </button>
        </div>
      )}
    </nav>
  );
}

function IntervalRecord({
  item,
  component,
  close,
}: {
  item: HistoricalInterval;
  component: string;
  close: () => void;
}) {
  return (
    <Modal
      open
      title={component}
      description={`Padrón ${item.padron} · ${item.family}`}
      onClose={close}
      layer={2}
      closeOnOutside
      className="history-record-dialog"
    >
      <div className="history-record">
        <SiteLabels sites={item.sites} />
        <div className={`history-record-overview ${item.valid ? '' : 'excluded'}`}>
          <div>
            <span className={`badge ${item.valid ? 'green' : 'orange'}`}>
              {item.valid ? 'Intervalo válido' : 'Excluido del cálculo'}
            </span>
            {!item.valid && (
              <p className="history-record-issue">{item.issue || 'Sin recorrido válido'}</p>
            )}
          </div>
          <div className="history-record-distance">
            <span>{item.valid ? 'Recorrido entre salidas' : 'Recorrido registrado'}</span>
            <strong>{km(item.distance_km)}</strong>
          </div>
        </div>
        <div className="history-events">
          {(['start', 'end'] as const).map((side, index) => (
            <section key={side}>
              <header className="history-event-header">
                <span className="history-event-number" aria-hidden="true">
                  {index + 1}
                </span>
                <span className="history-event-step">
                  {index === 0 ? 'Primera salida' : 'Siguiente salida'}
                </span>
                {side === 'start' && (
                  <span className="badge neutral">{labels[item.condition]}</span>
                )}
              </header>
              <h3>{date(item[`${side}_date`])}</h3>
              <strong className="history-event-product">
                {item[`${side}_description`] || 'Sin descripción registrada'}
              </strong>
              <small>Código ERP · {item[`${side}_codes`].join(' / ') || 'Sin código único'}</small>
              <dl>
                <div>
                  <dt>Orden de trabajo</dt>
                  <dd>{item[`${side}_work_order`] || '—'}</dd>
                </div>
                <div>
                  <dt>Kilometraje al registro</dt>
                  <dd>{km(item[`${side}_km`])}</dd>
                </div>
              </dl>
              {side === 'start' && item.quantity_applicable && (
                <p>
                  Cantidad neta:{' '}
                  {item.start_quantities?.length
                    ? item.start_quantities
                        .map(
                          (q) =>
                            `${number(q.quantity)} ${q.unit || '(sin unidad)'}${q.issue ? ` · ${q.issue}` : ''}`,
                        )
                        .join(' / ')
                    : 'Sin cantidad/unidad'}
                </p>
              )}
            </section>
          ))}
        </div>
        <details className="history-record-method">
          <summary>Sobre este intervalo</summary>
          <p className="history-note">
            Identificación del evento: {item.event_resolution || '—'}. Las salidas ERP son evidencia
            de movimientos; no confirman una instalación física.
          </p>
        </details>
      </div>
    </Modal>
  );
}

function Intervals({
  panel,
  scope,
  params,
  update,
  close,
}: {
  panel: HistoricalLifePanel;
  scope: HistoricalSummary;
  params: URLSearchParams;
  update: (patch: Patch, reset?: boolean, push?: boolean) => void;
  close: () => void;
}) {
  const status = ['valid', 'excluded', 'all'].includes(params.get('historyValid') || '')
    ? params.get('historyValid')!
    : scope.valid_intervals
      ? 'valid'
      : 'excluded';
  const offset = offsetOf(params.get('historyOffset'));
  const request = historyRequest({
    calculation_id: panel.calculation_id,
    component: panel.component,
    system: panel.system,
    family: scope.family,
    code: scope.code,
    condition: scope.condition,
    site: params.getAll('site'),
    valid: status === 'all' ? '' : String(status === 'valid'),
    offset: String(offset),
    limit: '20',
  });
  const query = useQuery({
    queryKey: ['historical-intervals', request],
    queryFn: ({ signal }) =>
      appApi<HistoricalIntervals>('/analisis/vida-historica/intervalos?' + request, { signal }),
    placeholderData: (previous, previousQuery) =>
      sameReadScope(previousQuery?.queryKey.at(-1), request) ? previous : undefined,
    staleTime: Infinity,
  });
  const data = query.data,
    selected = data?.items.find((item) => String(item.id) === params.get('historyInterval'));
  const start = useRef<HTMLDivElement>(null);
  return (
    <>
      <Modal
        open
        title={`Intervalos · ${panel.component}`}
        description={`${scope.family || 'Toda la flota'} · ${scope.code || 'Todos los códigos'} · ${labels[scope.condition]}`}
        onClose={close}
        wide
        layer={1}
        closeOnOutside
        className="history-interval-dialog"
      >
        <div className="history-interval-content" ref={start}>
          <div className="history-detail-metrics">
            <div>
              <span>Mediana</span>
              <strong>
                {scope.median_km == null ? 'Historial insuficiente' : km(scope.median_km)}
              </strong>
            </div>
            <div>
              <span>Intervalos válidos</span>
              <strong>{number(scope.valid_intervals)}</strong>
            </div>
            <div>
              <span>Rango central (25–75 %)</span>
              <strong>
                {scope.p25_km == null || scope.p75_km == null
                  ? '—'
                  : `${kilometers(scope.p25_km)}–${kilometers(scope.p75_km)} km`}
              </strong>
            </div>
          </div>
          <div className="history-result-bar">
            <label>
              Mostrar
              <select
                value={status}
                onChange={(event) =>
                  update(
                    {
                      historyValid: event.target.value,
                      historyOffset: null,
                      historyInterval: null,
                    },
                    false,
                  )
                }
              >
                <option value="valid">Intervalos válidos</option>
                <option value="excluded">Intervalos excluidos</option>
                <option value="all">Todos los intervalos</option>
              </select>
            </label>
            {query.isFetching && <small role="status">Consultando…</small>}
          </div>
          {query.error && <ErrorBox error={query.error} retry={() => void query.refetch()} />}
          {query.isPending && <Empty title="Consultando intervalos…" />}
          {data && !query.isError && (
            <>
              <div className="history-table-scroll" aria-busy={query.isFetching}>
                <table className="history-table history-interval-table">
                  <caption className="sr-only">Intervalos del componente</caption>
                  <thead>
                    <tr>
                      <th>Bus</th>
                      <th>Primera / siguiente salida</th>
                      <th>Recorrido</th>
                      <th>Resultado</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.items.map((item) => (
                      <tr
                        key={item.id}
                        onClick={(event) => {
                          if (!query.isPlaceholderData) {
                            event.currentTarget
                              .querySelector<HTMLButtonElement>('.history-row-trigger')
                              ?.focus();
                            update({ historyInterval: String(item.id) }, false, true);
                          }
                        }}
                      >
                        <td>
                          <button
                            className="history-row-trigger"
                            disabled={query.isPlaceholderData}
                            onClick={(event) => {
                              event.stopPropagation();
                              update({ historyInterval: String(item.id) }, false, true);
                            }}
                          >
                            Padrón {item.padron}
                            <ChevronRight size={16} />
                          </button>
                          <small>{item.family}</small>
                          <small>{labels[item.condition]}</small>
                        </td>
                        <td>
                          <strong>
                            {date(item.start_date)} → {date(item.end_date)}
                          </strong>
                          <small>
                            OT {item.start_work_order || '—'} → {item.end_work_order || '—'}
                          </small>
                        </td>
                        <td>
                          <strong>{km(item.distance_km)}</strong>
                        </td>
                        <td>
                          <span className={`badge ${item.valid ? 'green' : 'orange'}`}>
                            {item.valid ? 'Válido' : 'Excluido'}
                          </span>
                          {!item.valid && <small className="history-issue">{item.issue}</small>}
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
              <Pager
                total={data.total}
                offset={data.offset}
                limit={data.limit}
                busy={query.isFetching}
                label="Páginas de intervalos"
                onChange={(value) => {
                  update(
                    { historyOffset: value ? String(value) : null, historyInterval: null },
                    false,
                  );
                  start.current?.scrollIntoView({ block: 'start' });
                }}
              />
            </>
          )}
          <p className="history-note">
            Recorridos completos entre salidas. El último evento abierto no cuenta.
          </p>
        </div>
      </Modal>
      {selected && !query.isPlaceholderData && (
        <IntervalRecord
          item={selected}
          component={panel.component}
          close={() => update({ historyInterval: null }, false)}
        />
      )}
    </>
  );
}

export default function FleetHistorical() {
  const client = useQueryClient();
  const location = useLocation(),
    params = new URL(location, window.location.origin).searchParams;
  const calculation = params.get('historyCalculation') || '',
    component = params.get('component') || '',
    system = params.get('system') || '';
  const family = params.get('family') || '',
    code = params.get('code') || '';
  const condition = (
    ['GLOBAL', 'NUEVO', 'REPARADO'].includes(params.get('condition') || '')
      ? params.get('condition')
      : 'GLOBAL'
  ) as HistoricalCondition;
  const group = (
    ['family', 'code', 'family_code'].includes(params.get('groupBy') || '')
      ? params.get('groupBy')
      : 'family'
  ) as HistoricalGrouping;
  const offset = offsetOf(params.get('offset'));
  const [refreshing, setRefreshing] = useState(false),
    [refreshError, setRefreshError] = useState<Error | null>(null);
  const publication = usePublicationState(),
    results = useRef<HTMLDivElement>(null);
  function update(patch: Patch, reset = true, push = false) {
    const target = new URL(window.location.href);
    if (reset)
      for (const key of [
        'offset',
        'historyDetail',
        'historyValid',
        'historyOffset',
        'historyInterval',
      ])
        target.searchParams.delete(key);
    for (const [key, value] of Object.entries(patch)) {
      target.searchParams.delete(key);
      if (value != null)
        for (const entry of Array.isArray(value) ? value : [value])
          target.searchParams.append(key, entry);
    }
    navigate(target.pathname + target.search, false, !push);
  }
  const requestFor = (id: string, start = offset, resetSelection = false) =>
    historyRequest({
      calculation_id: id,
      component: resetSelection ? '' : component,
      system: resetSelection ? '' : system,
      family: resetSelection ? '' : family,
      code: resetSelection ? '' : code,
      condition: resetSelection ? 'GLOBAL' : condition,
      site: params.getAll('site'),
      group_by: group,
      offset: String(start),
      limit: '25',
    });
  const request = requestFor(calculation);
  const query = useQuery({
    queryKey: ['historical-life', 'fleet', request],
    queryFn: ({ signal }) =>
      appApi<HistoricalLifePanel>('/analisis/vida-historica?' + request, { signal }),
    placeholderData: (previous, previousQuery) =>
      sameReadScope(previousQuery?.queryKey.at(-1), request) ? previous : undefined,
    staleTime: Infinity,
    retry: false,
  });
  const data = query.data;
  const failedSelection = query.isError && Boolean(component || system);
  const picker = useQuery({
    queryKey: ['historical-life', 'fleet-picker', calculation],
    queryFn: ({ signal }) =>
      appApi<HistoricalLifePanel>(
        '/analisis/vida-historica?' + queryParams({ calculation_id: calculation, limit: '1' }),
        { signal },
      ),
    enabled: failedSelection,
    staleTime: Infinity,
    retry: false,
  });
  const options = data?.component_options ?? picker.data?.component_options ?? [];
  useEffect(() => {
    if (!calculation && data?.calculation_id && !query.isPlaceholderData) {
      client.setQueryData(['historical-life', 'fleet', requestFor(data.calculation_id)], data, {
        updatedAt: query.dataUpdatedAt,
      });
      update({ historyCalculation: data.calculation_id }, false);
    }
  }, [calculation, data?.calculation_id, query.isPlaceholderData, request, client]);
  async function refresh() {
    setRefreshing(true);
    setRefreshError(null);
    try {
      const next = await appApi<HistoricalLifePanel>(
        '/analisis/vida-historica?' + requestFor('', 0, failedSelection),
      );
      client.setQueryData(
        ['historical-life', 'fleet', requestFor(next.calculation_id, 0, failedSelection)],
        next,
      );
      update({
        ...(failedSelection
          ? { component: null, system: null, family: null, code: null, condition: null }
          : {}),
        historyCalculation: next.calculation_id,
        offset: null,
      });
    } catch (error) {
      setRefreshError(error as Error);
    } finally {
      setRefreshing(false);
    }
  }
  const waiting = !data || query.isPlaceholderData,
    failed = query.isError;
  const detail = params.get('historyDetail');
  const returnTo = safePartsReturn(params.get('partsReturn'));
  const comparisons = data?.comparisons.filter((item) => item.condition !== 'GLOBAL') || [];
  const scope =
    detail === 'all' ? data?.summary : data?.items.find((item) => scopeKey(item) === detail);
  const newer =
    calculation &&
    publication.data?.publications?.preventive_status?.calculation_id &&
    publication.data.publications.preventive_status.calculation_id !== calculation;
  function open(item: HistoricalSummary, all = false) {
    if (!waiting && !failed)
      update(
        {
          historyDetail: all ? 'all' : scopeKey(item),
          historyValid: item.valid_intervals ? 'valid' : 'excluded',
          historyOffset: null,
          historyInterval: null,
        },
        false,
        true,
      );
  }
  return (
    <section className="fleet-historical" aria-label={historicalLifeTitle}>
      {returnTo && (
        <PartsLink className="text-button history-back" href={returnTo}>
          ← Volver a Estado de piezas
        </PartsLink>
      )}
      <header className="history-heading">
        <div className="page-title-group">
          <span className="page-title-icon">
            <History size={24} />
          </span>
          <div>
            <h1>{historicalLifeTitle}</h1>
            <p>Compara los recorridos observados entre salidas de un componente.</p>
          </div>
        </div>
        <button
          className="button secondary"
          disabled={refreshing || query.isFetching}
          onClick={() => void refresh()}
        >
          <RefreshCw size={17} className={refreshing ? 'spin' : ''} />
          Actualizar datos
        </button>
      </header>
      {newer && (
        <div className="notice history-publication">
          Hay una publicación más reciente. Pulsa Actualizar datos para consultarla.
        </div>
      )}
      {refreshError ? (
        <ErrorBox error={refreshError} retry={() => void refresh()} />
      ) : query.error ? (
        <ErrorBox
          error={query.error}
          retry={() => {
            void query.refetch();
            if (picker.isError) void picker.refetch();
          }}
        />
      ) : null}
      <div className="history-controls-panel">
        <HistoricalPicker
          value={{ component, system }}
          options={options}
          disabled={refreshing || !options.length}
          onChange={(item) => {
            setRefreshError(null);
            update(
              {
                component: item.component,
                system: item.system,
                family: null,
                code: null,
                condition: null,
              },
              true,
              true,
            );
          }}
        />
        {data && !data.selection_required && (
          <FilterToolbar
            className="history-filters"
            additionalSelections={[
              ...(family
                ? [
                    {
                      key: 'family',
                      label: 'Familia',
                      value: family,
                      remove: () => update({ family: null }),
                    },
                  ]
                : []),
              ...(code
                ? [
                    {
                      key: 'code',
                      label: 'Código',
                      value: code,
                      remove: () => update({ code: null }),
                    },
                  ]
                : []),
              ...(condition !== 'GLOBAL'
                ? [
                    {
                      key: 'condition',
                      label: 'Condición',
                      value: labels[condition],
                      remove: () => update({ condition: null }),
                    },
                  ]
                : []),
            ]}
          >
            <SiteFilter
              calculation={calculation}
              selected={params.getAll('site')}
              onChange={(v) => update({ site: v })}
            />
            <label>
              <span className="history-icon-label">
                <SlidersHorizontal size={16} aria-hidden="true" />
                Condición
              </span>
              <select
                value={condition}
                onChange={(event) => update({ condition: event.target.value })}
              >
                <option value="GLOBAL">Todas</option>
                <option value="NUEVO">Nuevo</option>
                <option value="REPARADO">Reparado</option>
              </select>
            </label>
            <label>
              <span className="history-icon-label">
                <BusFront size={16} aria-hidden="true" />
                Familia
              </span>
              <select
                value={family}
                onChange={(event) => update({ family: event.target.value || null })}
              >
                <option value="">Toda la flota</option>
                {data.families.map((value) => (
                  <option key={value}>{value}</option>
                ))}
              </select>
            </label>
            <label>
              <span className="history-icon-label">
                <Tag size={16} aria-hidden="true" />
                Código ERP
              </span>
              <select
                value={code}
                onChange={(event) => update({ code: event.target.value || null })}
              >
                <option value="">Todos los códigos</option>
                {data.codes.map((value) => (
                  <option key={value}>{value}</option>
                ))}
              </select>
            </label>
            <label>
              <span className="history-icon-label">
                <Layers size={16} aria-hidden="true" />
                Desglosar por
              </span>
              <select value={group} onChange={(event) => update({ groupBy: event.target.value })}>
                <option value="family">Familia</option>
                <option value="code">Código</option>
                <option value="family_code">Familia y código</option>
              </select>
            </label>
            <button
              className="text-button"
              disabled={
                !params.getAll('site').length &&
                !family &&
                !code &&
                condition === 'GLOBAL' &&
                group === 'family' &&
                !offset
              }
              onClick={() =>
                update({ site: null, family: null, code: null, condition: null, groupBy: null })
              }
            >
              Limpiar
            </button>
          </FilterToolbar>
        )}
      </div>
      {!data && !failed && <Empty title="Consultando historial…" />}
      {data?.selection_required && (
        <Empty title="Elige un componente para comenzar">Busca por nombre o sistema.</Empty>
      )}
      {data && !data.selection_required && (
        <div aria-busy={query.isFetching}>
          {waiting && (
            <p className="history-note" role="status">
              Consultando selección…
            </p>
          )}
          <div className="history-summary">
            <div>
              <span className="history-icon-label">
                <History size={18} aria-hidden="true" />
                {data.summary.metric_kind === 'output_interval'
                  ? 'Intervalo entre salidas · mediana'
                  : 'Duración observada · mediana'}
              </span>
              <strong>
                {data.summary.median_km == null
                  ? 'Historial insuficiente'
                  : km(data.summary.median_km)}
              </strong>
              <small>
                {number(data.summary.valid_intervals)} intervalos válidos · mínimo{' '}
                {data.minimum_intervals}
              </small>
            </div>
            <div>
              <span className="history-icon-label">
                <Gauge size={18} aria-hidden="true" />
                Frecuencia vigente
              </span>
              <strong>{frequency(data.summary)}</strong>
              {data.summary.missing_references > 0 && (
                <small>{number(data.summary.missing_references)} referencias sin frecuencia</small>
              )}
            </div>
            <div>
              <span className="history-icon-label">
                <BusFront size={18} aria-hidden="true" />
                Buses con evidencia
              </span>
              <strong>{number(data.summary.affected_vehicles)}</strong>
              <small>{number(data.summary.excluded_intervals)} intervalos excluidos</small>
            </div>
          </div>
          {comparisons.length > 1 && (
            <section className="history-comparison" aria-label="Comparación por condición">
              {comparisons.map((item) => (
                <button
                  className={item.condition === condition ? 'selected' : ''}
                  key={item.condition}
                  disabled={waiting || failed}
                  onClick={() => update({ condition: item.condition })}
                >
                  <span className="history-icon-label">
                    <span className="history-condition-icon">
                      {item.condition === 'REPARADO' ? (
                        <Wrench size={18} aria-hidden="true" />
                      ) : (
                        <Sparkles size={18} aria-hidden="true" />
                      )}
                    </span>
                    {labels[item.condition]}
                  </span>
                  <strong>
                    {item.median_km == null ? 'Historial insuficiente' : km(item.median_km)}
                  </strong>
                  <small>{number(item.valid_intervals)} intervalos válidos</small>
                </button>
              ))}
            </section>
          )}
          {data.summary.metric_kind === 'output_interval' && (
            <p className="history-note">
              En líquidos, el intervalo incluye cambios y rellenos; no mide su duración ni el
              consumo real.
            </p>
          )}
          {group !== 'family' && data.summary.unattributed_intervals > 0 && (
            <div className="notice">
              {number(data.summary.unattributed_intervals)} intervalos con varios códigos solo
              pueden consultarse por familia, sin atribuirlos a un código.
            </div>
          )}
          <article className="history-results" ref={results}>
            <header className="history-result-bar">
              <div>
                <h2>
                  Por{' '}
                  {group === 'family'
                    ? 'familia'
                    : group === 'code'
                      ? 'código'
                      : 'familia y código'}
                </h2>
                <small>{number(data.total)} grupos</small>
              </div>
              <button
                className="button secondary"
                disabled={waiting || failed}
                onClick={() => open(data.summary, true)}
              >
                Ver todos los intervalos
              </button>
            </header>
            <ul className="history-group-list" aria-label="Comparación de intervalos históricos">
              {data.items.map((item) => (
                <li key={scopeKey(item)}>
                  <button
                    type="button"
                    className="history-group-card"
                    disabled={waiting || failed}
                    aria-label={`Ver intervalos ${item.family || 'flota'} ${item.code || 'todos los códigos'} ${labels[item.condition]}`}
                    onClick={(event) => {
                      event.currentTarget.focus();
                      open(item);
                    }}
                  >
                    <span className="history-group-icon">
                      <History size={23} aria-hidden="true" />
                    </span>
                    <span className="history-group-name">
                      <strong>
                        {group === 'code' ? item.code : item.family || 'Toda la flota'}
                      </strong>
                      <small>
                        {labels[item.condition]}
                        {group === 'family_code' && item.code ? ` · ${item.code}` : ''}
                      </small>
                    </span>
                    <span className="history-group-median">
                      <strong>
                        {item.median_km == null ? 'Historial insuficiente' : km(item.median_km)}
                      </strong>
                      <small>
                        {item.median_km == null
                          ? `Mínimo ${data.minimum_intervals} intervalos válidos`
                          : 'mediana observada'}
                      </small>
                    </span>
                    <span className="history-group-sample">
                      <strong>{number(item.valid_intervals)}</strong>
                      <small>intervalos · {number(item.affected_vehicles)} buses</small>
                    </span>
                    <span className="history-group-reference">
                      <small>Frecuencia vigente</small>
                      <strong>{frequency(item)}</strong>
                      {item.missing_references > 0 && <small>Referencia incompleta</small>}
                    </span>
                    <span className="history-group-tags">
                      {item.excluded_intervals > 0 && (
                        <span className="badge neutral">
                          {number(item.excluded_intervals)} excluidos
                        </span>
                      )}
                    </span>
                    <ChevronRight size={18} aria-hidden="true" />
                  </button>
                </li>
              ))}
            </ul>
            {!data.items.length && (
              <Empty title="No hay grupos para estos filtros">
                Prueba agrupar por familia para incluir eventos sin código único.
              </Empty>
            )}
            <Pager
              label="Páginas del histórico"
              total={data.total}
              offset={data.offset}
              limit={data.limit}
              busy={query.isFetching}
              onChange={(value) => {
                update({ offset: value ? String(value) : null });
                results.current?.scrollIntoView({ block: 'start' });
              }}
            />
          </article>
          {data.summary.metric_kind === 'output_interval' && (
            <details className="history-method">
              <summary>Salidas por recorrido</summary>
              <QuantityRates summary={data.summary} minimum={data.minimum_intervals} />
            </details>
          )}
          <details className="history-method">
            <summary>Criterios del cálculo</summary>
            <div>
              <p>
                La mediana usa intervalos completos y válidos entre salidas ERP. No confirma una
                instalación física ni modifica la frecuencia vigente.
              </p>
              <p>
                Los códigos .R y .U se consideran reparados; los demás, nuevos. Si una salida reúne
                varios códigos, basta uno reparado para clasificar el conjunto como Reparado.
              </p>
              <p>
                Los conjuntos sin identificación individual quedan excluidos. Las cantidades se
                separan por unidad y no incluyen el último evento abierto.
              </p>
              <small>Historial hasta {date(data.cutoff_date)}</small>
            </div>
          </details>
        </div>
      )}
      {scope && data && !waiting && !failed && (
        <Intervals
          panel={data}
          scope={scope}
          params={params}
          update={update}
          close={() =>
            update(
              {
                historyDetail: null,
                historyValid: null,
                historyOffset: null,
                historyInterval: null,
              },
              false,
            )
          }
        />
      )}
    </section>
  );
}
