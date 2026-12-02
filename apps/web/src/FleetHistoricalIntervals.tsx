import { useRef, type RefObject } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ChevronRight } from 'lucide-react';
import { appApi, date, number } from './api';
import { kilometers } from './distanceFormat';
import { FleetPager } from './FleetPager';
import { SiteLabels } from './SiteFilter';
import type {
  HistoricalInterval,
  HistoricalIntervals,
  HistoricalLifePanel,
  HistoricalSummary,
} from './historicalLifeApi';
import {
  historicalMedian,
  historyConditionLabels as labels,
  historyKilometers as km,
} from './fleetHistoricalLabels';
import { historyRequest, updateHistoryQuery } from './fleetHistoricalQuery';
import { fleetOffset } from './listControls';
import { sameReadScope } from './queryFilters';
import { Empty, ErrorBox, Modal } from './ui';

function IntervalOverview({ item }: { item: HistoricalInterval }) {
  return (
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
  );
}

function quantityLabel(quantity: NonNullable<HistoricalInterval['start_quantities']>[number]) {
  const issue = quantity.issue ? ` · ${quantity.issue}` : '';
  return `${number(quantity.quantity)} ${quantity.unit || '(sin unidad)'}${issue}`;
}

function IntervalQuantity({ item }: { item: HistoricalInterval }) {
  if (!item.quantity_applicable) return null;
  return (
    <p>
      Cantidad neta:{' '}
      {item.start_quantities?.length
        ? item.start_quantities.map(quantityLabel).join(' / ')
        : 'Sin cantidad/unidad'}
    </p>
  );
}

function IntervalEvent({ item, side }: { item: HistoricalInterval; side: 'start' | 'end' }) {
  const first = side === 'start';
  return (
    <section>
      <header className="history-event-header">
        <span className="history-event-number" aria-hidden="true">
          {first ? 1 : 2}
        </span>
        <span className="history-event-step">{first ? 'Primera salida' : 'Siguiente salida'}</span>
        {first && <span className="badge neutral">{labels[item.condition]}</span>}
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
      {first && <IntervalQuantity item={item} />}
    </section>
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
        <IntervalOverview item={item} />
        <div className="history-events">
          <IntervalEvent item={item} side="start" />
          <IntervalEvent item={item} side="end" />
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

type IntervalStatus = 'valid' | 'excluded' | 'all';

function intervalStatus(value: string | null, scope: HistoricalSummary): IntervalStatus {
  if (value === 'valid' || value === 'excluded' || value === 'all') return value;
  return scope.valid_intervals ? 'valid' : 'excluded';
}

function readIntervals(
  panel: HistoricalLifePanel,
  scope: HistoricalSummary,
  params: URLSearchParams,
) {
  const status = intervalStatus(params.get('historyValid'), scope);
  const offset = fleetOffset(params.get('historyOffset'));
  const request = historyRequest({
    calculation_id: panel.calculation_id,
    component: panel.component,
    system: panel.system,
    family: scope.family,
    code: scope.code || params.getAll('code'),
    condition: scope.condition,
    site: params.getAll('site'),
    valid: status === 'all' ? '' : String(status === 'valid'),
    offset: String(offset),
    limit: '20',
  });
  return { status, request };
}

function useIntervals(request: string) {
  return useQuery({
    queryKey: ['historical-intervals', request],
    queryFn: ({ signal }) =>
      appApi<HistoricalIntervals>('/analisis/vida-historica/intervalos?' + request, { signal }),
    placeholderData: (previous, previousQuery) =>
      sameReadScope(previousQuery?.queryKey.at(-1), request) ? previous : undefined,
    staleTime: Infinity,
  });
}

function IntervalMetrics({ scope }: { scope: HistoricalSummary }) {
  const { median_km, valid_intervals, p25_km, p75_km } = scope;
  const range =
    p25_km == null || p75_km == null ? '—' : `${kilometers(p25_km)}–${kilometers(p75_km)} km`;
  return (
    <div className="history-detail-metrics">
      <div>
        <span>Mediana</span>
        <strong>{historicalMedian(median_km)}</strong>
      </div>
      <div>
        <span>Intervalos válidos</span>
        <strong>{number(valid_intervals)}</strong>
      </div>
      <div>
        <span>Rango central (25–75 %)</span>
        <strong>{range}</strong>
      </div>
    </div>
  );
}

function selectIntervalStatus(value: string) {
  updateHistoryQuery({ historyValid: value, historyOffset: null, historyInterval: null }, false);
}

function IntervalToolbar({ status, busy }: { status: IntervalStatus; busy: boolean }) {
  return (
    <div className="history-result-bar">
      <label>
        Mostrar
        <select value={status} onChange={(event) => selectIntervalStatus(event.target.value)}>
          <option value="valid">Intervalos válidos</option>
          <option value="excluded">Intervalos excluidos</option>
          <option value="all">Todos los intervalos</option>
        </select>
      </label>
      {busy && <small role="status">Consultando…</small>}
    </div>
  );
}

function selectInterval(item: HistoricalInterval) {
  updateHistoryQuery({ historyInterval: String(item.id) }, false, true);
}

function IntervalResult({ item }: { item: HistoricalInterval }) {
  return (
    <td>
      <span className={`badge ${item.valid ? 'green' : 'orange'}`}>
        {item.valid ? 'Válido' : 'Excluido'}
      </span>
      {!item.valid && <small className="history-issue">{item.issue}</small>}
    </td>
  );
}

function IntervalRow({ item, busy }: { item: HistoricalInterval; busy: boolean }) {
  return (
    <tr
      onClick={(event) => {
        if (busy) return;
        event.currentTarget.querySelector<HTMLButtonElement>('.history-row-trigger')?.focus();
        selectInterval(item);
      }}
    >
      <td>
        <button
          className="history-row-trigger"
          disabled={busy}
          onClick={(event) => {
            event.stopPropagation();
            selectInterval(item);
          }}
        >
          Padrón {item.padron} <ChevronRight size={16} />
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
      <IntervalResult item={item} />
    </tr>
  );
}

function IntervalTable({
  data,
  busy,
  placeholder,
}: {
  data: HistoricalIntervals;
  busy: boolean;
  placeholder: boolean;
}) {
  return (
    <div className="history-table-scroll" aria-busy={busy}>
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
            <IntervalRow key={item.id} item={item} busy={placeholder} />
          ))}
        </tbody>
      </table>
    </div>
  );
}

function pageIntervals(value: number, start: RefObject<HTMLDivElement | null>) {
  updateHistoryQuery({ historyOffset: value ? String(value) : null, historyInterval: null }, false);
  start.current?.scrollIntoView({ block: 'start' });
}

function IntervalResults({
  query,
  status,
  start,
}: {
  query: ReturnType<typeof useIntervals>;
  status: IntervalStatus;
  start: RefObject<HTMLDivElement | null>;
}) {
  if (query.error) return <ErrorBox error={query.error} retry={() => void query.refetch()} />;
  if (query.isPending) return <Empty title="Consultando intervalos…" />;
  const data = query.data;
  if (!data) return null;
  return (
    <>
      <IntervalTable data={data} busy={query.isFetching} placeholder={query.isPlaceholderData} />
      {!data.items.length && (
        <Empty
          title={
            status === 'excluded'
              ? 'No hay intervalos excluidos'
              : 'No hay intervalos para esta selección'
          }
        />
      )}
      <FleetPager
        total={data.total}
        offset={data.offset}
        limit={data.limit}
        busy={query.isFetching}
        label="Páginas de intervalos"
        onChange={(value) => pageIntervals(value, start)}
      />
    </>
  );
}

export function Intervals({
  panel,
  scope,
  params,
  close,
}: {
  panel: HistoricalLifePanel;
  scope: HistoricalSummary;
  params: URLSearchParams;
  close: () => void;
}) {
  const { status, request } = readIntervals(panel, scope, params);
  const query = useIntervals(request);
  const interval = params.get('historyInterval');
  const selected = query.data?.items.find((item) => String(item.id) === interval);
  const start = useRef<HTMLDivElement>(null);
  const selectedCodes = params.getAll('code').filter(Boolean);
  const codeLabel =
    scope.code ||
    (selectedCodes.length ? `${selectedCodes.length} códigos seleccionados` : 'Todos los códigos');
  return (
    <>
      <Modal
        open
        title={`Intervalos · ${panel.component}`}
        description={`${scope.family || 'Toda la flota'} · ${codeLabel} · ${labels[scope.condition]}`}
        onClose={close}
        wide
        layer={1}
        closeOnOutside
        className="history-interval-dialog"
      >
        <div className="history-interval-content" ref={start}>
          <IntervalMetrics scope={scope} />
          <IntervalToolbar status={status} busy={query.isFetching} />
          <IntervalResults query={query} status={status} start={start} />
          <p className="history-note">
            Recorridos completos entre salidas. El último evento abierto no cuenta.
          </p>
        </div>
      </Modal>
      {selected && !query.isPlaceholderData && (
        <IntervalRecord
          item={selected}
          component={panel.component}
          close={() => updateHistoryQuery({ historyInterval: null }, false)}
        />
      )}
    </>
  );
}
