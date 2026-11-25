import { kilometers } from './distanceFormat';
import { SiteLabels } from './SiteFilter';
import './styles/alerts.css';
import './styles/alerts-workspace.css';
import { searchHint } from './textSearch';
import { useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ArrowUpRight,
  Bell,
  ChevronRight,
  Droplets,
  Gauge,
  Info,
  RefreshCw,
  Repeat2,
  Search,
  ShieldAlert,
} from 'lucide-react';
import { ApiError, alertLabels, date, number, type AlertStatus } from './api';
import { canWrite } from './session';
import { Empty, ErrorBox, Modal } from './ui';
import { navigate, resolveRoute, useLocation, useViewActive } from './navigation';
import { AlertsNavigation } from './AlertsNavigation';
import { PartsLink } from './FleetPartsNavigation';
import { useDraft } from './NavigationGuard';
import { requestNavigation } from './navigationBlocker';
import { textSearch } from './textSearch';
import {
  alertsApi,
  alertKinds,
  type AlertKind,
  type AlertSummary,
  type SevereAlert,
  type SevereAlertDetail,
} from './alertsApi';
import { AlertConfiguration } from './AlertConfiguration';

function metric(value: unknown, distance = false) {
  if (value === null || value === undefined || value === '' || !Number.isFinite(Number(value)))
    return '—';
  return distance ? kilometers(Number(value)) : number(Number(value));
}
function metricsText(item: SevereAlert) {
  const m = item.metrics;
  if (item.kind === 'overdue')
    return `${metric(m.distance_km, true)} / ${metric(m.frequency_km, true)} km · ${metric(m.percent)}% · exceso ${metric(m.excess_km, true)} km`;
  if (item.kind === 'liquid')
    return `${metric(m.quantity_gallons)} GLN · ${metric(m.ratio)}× el promedio ${m.reference_scope === 'family' ? 'familiar' : 'de flota'} · +${metric(m.difference_percent)}%`;
  if (item.kind === 'repeated')
    return m.case_type === 'QUOTA_EXCEEDED'
      ? `${metric(m.quantity)} ${m.unit} · cupo ${metric(m.quota)}`
      : `${metric(m.km_between, true)} / ${metric(m.frequency_km, true)} km · ${metric(m.life_percent)}% de vida`;
  return String(m.reason ?? 'No cumple la compatibilidad declarada');
}
function rowMetric(item: SevereAlert) {
  const m = item.metrics;
  if (item.kind === 'overdue') return `${metric(m.excess_km, true)} km de exceso`;
  if (item.kind === 'liquid') return `${metric(m.ratio)}× el promedio comparable`;
  if (item.kind === 'repeated')
    return m.case_type === 'QUOTA_EXCEEDED'
      ? `${metric(m.quantity)} ${m.unit || ''} · cupo ${metric(m.quota)}`
      : `${metric(m.km_between, true)} km entre salidas`;
  return metricsText(item);
}

const kindIcons = {
  incompatibility: ShieldAlert,
  overdue: Gauge,
  liquid: Droplets,
  repeated: Repeat2,
};
const offsetOf = (value: string | null) =>
  Number.isSafeInteger(Number(value)) && Number(value) >= 0 ? Number(value) : 0;

export function OperationalAlerts() {
  const active = useViewActive();
  const client = useQueryClient();
  const location = useLocation();
  const route = resolveRoute(location);
  const settings = route.view?.[0] === 'configuracion';
  const url = new URL(location, window.location.origin);
  const pinned = url.searchParams.get('alertsCalculation') || '';
  const kind = url.searchParams.get('kind') || '';
  const view = url.searchParams.get('view') || 'active';
  const subject = url.searchParams.get('subject') || '';
  const search = url.searchParams.get('query') || '';
  const offset = offsetOf(url.searchParams.get('offset'));
  const selected = url.searchParams.get('alert_case') || '';
  const target = url.searchParams.get('target') || '';
  const [componentSearch, setComponentSearch] = useState('');
  function update(values: Record<string, string | null>, replace = false, force = false) {
    const next = new URLSearchParams(window.location.search);
    for (const [key, value] of Object.entries(values)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    navigate(window.location.pathname + (next.size ? `?${next}` : ''), false, replace, force);
  }
  const summary = useQuery({
    queryKey: ['operational-alert-summary'],
    queryFn: ({ signal }) => alertsApi<AlertSummary>('/resumen', { signal }),
    enabled: !settings,
    refetchOnWindowFocus: false,
  });
  const fixed = useQuery({
    queryKey: ['operational-alert-summary', pinned],
    queryFn: ({ signal }) =>
      alertsApi<AlertSummary>(`/resumen?calculation_id=${encodeURIComponent(pinned)}`, { signal }),
    enabled: !!pinned && !settings,
    refetchOnWindowFocus: false,
  });
  useEffect(() => {
    if (!settings && !pinned && summary.data?.available && summary.data.calculation_id)
      update({ alertsCalculation: summary.data.calculation_id }, true);
  }, [settings, pinned, summary.data?.calculation_id]);
  const published = pinned ? fixed.data : summary.data;
  const [debounced, setDebounced] = useState(search);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(search), 250);
    return () => clearTimeout(timer);
  }, [search]);
  const params = new URLSearchParams({
    calculation_id: pinned || '',
    view:
      view in alertLabels
        ? ['resolved', 'dismissed'].includes(view)
          ? 'attended'
          : 'active'
        : view,
    offset: String(offset),
    limit: '25',
  });
  if (view in alertLabels) params.set('attention', view);
  if (kind) params.set('kind', kind);
  if (subject) params.set('subject_id', subject);
  if (debounced) params.set('query', debounced);
  if (target) params.set('target', target);
  const list = useQuery({
    queryKey: ['operational-alerts', pinned, params.toString()],
    queryFn: ({ signal }) =>
      alertsApi<{ items: SevereAlert[]; total: number }>(`?${params}`, { signal }),
    enabled: !!pinned && !!published?.available && !settings,
    placeholderData: (previous, previousQuery) =>
      previousQuery?.queryKey[1] === pinned ? previous : undefined,
  });
  const changed =
    !!pinned && !!summary.data?.calculation_id && summary.data.calculation_id !== pinned;
  async function refresh() {
    const next = await summary.refetch();
    if (!active.current) return;
    if (next.data?.available && next.data.calculation_id) {
      if (next.data.calculation_id !== pinned)
        update({ alertsCalculation: next.data.calculation_id, offset: null, alert_case: null });
      else {
        void fixed.refetch();
        void list.refetch();
      }
    }
  }
  function filter(values: Record<string, string | null>) {
    update({ ...values, offset: null, alert_case: null });
  }
  if (settings) return <AlertConfiguration />;
  const failure = pinned ? fixed.error : summary.error;
  return (
    <section className="severe-alerts sa-workspace">
      <header className="page-heading">
        <div className="page-title-group">
          <span className="page-title-icon">
            <Bell size={26} aria-hidden="true" />
          </span>
          <div>
            <h1>Alertas</h1>
            <p>Prioriza los casos y registra su atención.</p>
          </div>
        </div>
        <button
          className="button secondary"
          disabled={summary.isFetching || fixed.isFetching}
          onClick={() => requestNavigation(() => void refresh())}
        >
          <RefreshCw size={18} aria-hidden="true" /> Actualizar datos
        </button>
      </header>
      <AlertsNavigation />
      {failure ? (
        <>
          <ErrorBox error={failure} retry={() => void (pinned ? fixed : summary).refetch()} />
          {pinned && (
            <button
              className="button secondary"
              onClick={() => update({ alertsCalculation: null, alert_case: null, offset: null })}
            >
              Abrir versión actual
            </button>
          )}
        </>
      ) : !published ? (
        <Empty title="Cargando alertas…" />
      ) : !published.available ? (
        <Empty title={published.status || 'Pendiente de cálculo'} />
      ) : (
        <>
          <div className="sa-toolbar">
            <span className="sa-caption">Solo casos severos</span>
            <span
              className="sa-info"
              tabIndex={0}
              title={`Evaluación al ${date(published.cutoff)}. ${number(published.indeterminate)} evaluaciones sin datos suficientes.`}
            >
              <Info size={16} aria-hidden="true" />
              <span className="sr-only">Información de la evaluación</span>
            </span>
            {changed ? (
              <button
                className="text-button"
                onClick={() => requestNavigation(() => void refresh())}
              >
                Actualizar vista
              </button>
            ) : summary.data?.status || summary.data?.pending_update ? (
              <span className="sa-caption">{summary.data.status || 'Actualización pendiente'}</span>
            ) : null}
          </div>
          {summary.error && <ErrorBox error={summary.error} retry={() => void summary.refetch()} />}
          <div className="sa-counts" aria-label="Casos por atender de toda la publicación">
            {Object.entries(alertKinds).map(([value, label]) => {
              const Icon = kindIcons[value as AlertKind];
              return (
                <button
                  key={value}
                  aria-pressed={kind === value}
                  onClick={() => filter({ kind: kind === value ? null : value })}
                >
                  <span>
                    <Icon size={19} aria-hidden="true" />
                    {label}
                  </span>
                  <strong>{number(published.counts[value as AlertKind] ?? 0)}</strong>
                </button>
              );
            })}
          </div>
          <section className="sa-panel">
            <div className="sa-quick" aria-label="Vistas rápidas">
              <button
                className="button secondary"
                aria-pressed={view === 'active'}
                onClick={() => filter({ view: null })}
              >
                Por atender
              </button>
              <button
                className="button secondary"
                aria-pressed={view === 'attended'}
                onClick={() => filter({ view: 'attended' })}
              >
                Atendidas
              </button>
              <button
                className="button secondary"
                aria-pressed={view === 'history'}
                onClick={() => filter({ view: 'history' })}
              >
                Historial
              </button>
            </div>
            <div className="sa-filters">
              <label>
                Buscar
                <span className="sa-search">
                  <Search size={18} aria-hidden="true" />
                  <input
                    placeholder="Padrón, código, descripción u OT"
                    title={searchHint}
                    value={search}
                    onChange={(e) => filter({ query: e.target.value || null })}
                  />
                </span>
              </label>
              <div className="sa-component-filter">
                <label>
                  Componente
                  <select
                    value={subject}
                    onChange={(e) => filter({ subject: e.target.value || null })}
                  >
                    <option value="">Todos</option>
                    {published.components.map((c) => (
                      <option
                        key={c.id}
                        value={c.id}
                        hidden={
                          !!componentSearch &&
                          !textSearch(componentSearch, { words: true, ignoreAccents: true })(
                            `${c.component} ${c.system}`,
                          ) &&
                          c.id !== subject
                        }
                      >
                        {c.component}
                        {c.system ? ` · ${c.system}` : ''}
                      </option>
                    ))}
                  </select>
                </label>
                <details>
                  <summary>Buscar componente</summary>
                  <input
                    aria-label="Buscar componente"
                    title={searchHint}
                    placeholder="Nombre o sistema…"
                    value={componentSearch}
                    onChange={(e) => setComponentSearch(e.target.value)}
                  />
                </details>
              </div>
              <label>
                Mostrar
                <select
                  value={view}
                  onChange={(e) =>
                    filter({ view: e.target.value === 'active' ? null : e.target.value })
                  }
                >
                  <option value="active">Por atender</option>
                  <option value="pending">Pendientes</option>
                  <option value="reviewed">Revisadas</option>
                  <option value="in_progress">En curso</option>
                  <option value="attended">Atendidas</option>
                  <option value="resolved">Resueltas</option>
                  <option value="dismissed">Descartadas</option>
                  <option value="history">Historial completo</option>
                </select>
              </label>
              <button
                className="text-button"
                onClick={() => {
                  setComponentSearch('');
                  filter({ kind: null, subject: null, query: null, target: null, view: null });
                }}
              >
                Limpiar
              </button>
            </div>
            {target === 'mp' && (
              <p className="sa-caption">
                Mantenimientos preventivos{' '}
                <button className="text-button" onClick={() => filter({ target: null })}>
                  Mostrar todos los casos
                </button>
              </p>
            )}
            {list.error ? (
              <ErrorBox error={list.error} retry={() => void list.refetch()} />
            ) : list.isPending ? (
              <Empty title="Cargando casos…" />
            ) : !list.data?.items.length ? (
              <Empty title="Sin alertas con estos filtros" />
            ) : (
              <>
                <div className="sa-list-header" aria-hidden="true">
                  <span>Componente / bus</span>
                  <span>Motivo</span>
                  <span>Atención</span>
                </div>
                <div className="sa-list" aria-busy={list.isFetching}>
                  {list.data.items.map((item) => (
                    <button
                      className="sa-row"
                      id={`alert-${item.id}`}
                      key={item.id}
                      disabled={list.isPlaceholderData || search !== debounced}
                      onClick={() => update({ alert_case: item.id })}
                    >
                      <div>
                        <strong>{item.component}</strong>
                        <span>Padrón {item.padron}</span>
                        <small>{item.family}</small>
                      </div>
                      <div>
                        <span className="sa-kind">{alertKinds[item.kind]}</span>
                        <strong>{rowMetric(item)}</strong>
                        <small>{date(item.event_date)}</small>
                      </div>
                      <div>
                        <span
                          className={`component-status ${item.status === 'pending' ? 'pending' : 'correct'}`}
                        >
                          {alertLabels[item.status]}
                        </span>
                        {item.persists && <small>La condición persiste</small>}
                        {item.condition_state === 'indeterminate' && (
                          <small>Sin datos para confirmar</small>
                        )}
                        {item.condition_state === 'not_detected' && (
                          <small>Ya no cumple el criterio</small>
                        )}
                      </div>
                      <ChevronRight size={18} aria-hidden="true" />
                    </button>
                  ))}
                </div>
              </>
            )}
            {!!list.data?.total && (
              <div className="sa-pagination">
                <span>
                  {offset + 1}–{Math.min(offset + 25, list.data.total)} de {number(list.data.total)}
                </span>
                <div>
                  <button
                    className="button secondary"
                    disabled={!offset || list.isFetching}
                    onClick={() =>
                      update({ offset: String(Math.max(offset - 25, 0)), alert_case: null })
                    }
                  >
                    Anterior
                  </button>
                  <button
                    className="button secondary"
                    disabled={offset + 25 >= list.data.total || list.isFetching}
                    onClick={() => update({ offset: String(offset + 25), alert_case: null })}
                  >
                    Siguiente
                  </button>
                </div>
              </div>
            )}
          </section>
          {selected && pinned && (
            <AlertDetail
              key={selected}
              id={selected}
              calculation={pinned}
              returnTo={location}
              refresh={async () => {
                await detailRefresh();
              }}
              close={() => update({ alert_case: null }, false, true)}
              saved={() => {
                void client.invalidateQueries({ queryKey: ['operational-alerts'] });
                void client.invalidateQueries({ queryKey: ['operational-alert-summary'] });
              }}
            />
          )}
        </>
      )}
    </section>
  );
  async function detailRefresh() {
    const next = await summary.refetch();
    if (!active.current) return;
    if (next.error) throw next.error;
    if (next.data?.available && next.data.calculation_id && next.data.calculation_id !== pinned) {
      client.setQueryData(['operational-alert-summary', next.data.calculation_id], next.data);
      update({ alertsCalculation: next.data.calculation_id, offset: null }, false, true);
    }
  }
}

function AlertDetail({
  id,
  calculation,
  close,
  saved,
  refresh,
  returnTo,
}: {
  id: string;
  calculation: string;
  close: () => void;
  saved: () => void;
  refresh: () => Promise<void>;
  returnTo: string;
}) {
  const client = useQueryClient();
  const detail = useQuery({
    queryKey: ['operational-alert-detail', id, calculation],
    queryFn: ({ signal }) =>
      alertsApi<SevereAlertDetail>(`/${id}?calculation_id=${calculation}`, { signal }),
  });
  const [evidence, setEvidence] = useState(false);
  const [offset, setOffset] = useState(0);
  useEffect(() => {
    setOffset(0);
  }, [calculation]);
  const entries = useQuery({
    queryKey: ['operational-alert-evidence', id, calculation, offset],
    queryFn: ({ signal }) =>
      alertsApi<{ items: Record<string, unknown>[]; total: number }>(
        `/${id}/evidencia?calculation_id=${calculation}&offset=${offset}`,
        { signal },
      ),
    enabled: evidence,
  });
  const [status, setStatus] = useState<AlertStatus>('reviewed');
  const [comment, setComment] = useState('');
  const [error, setError] = useState<Error>();
  const [saving, setSaving] = useState(false);
  const value = detail.data;
  const releaseDraft = useDraft(!!comment.trim() || status !== 'reviewed');
  const uncertain = error instanceof ApiError && error.uncertain;
  const closeDetail = () => {
    if (!saving) requestNavigation(close);
  };
  const returnParams = new URLSearchParams({ alertsReturn: returnTo });
  const busLink = value
    ? `/app/flota/vehiculos/${encodeURIComponent(value.padron)}?${returnParams}`
    : '';
  const componentLink = value
    ? `/app/catalogo/componentes/detalle?${new URLSearchParams({ entity_component: value.component, entity_system: value.system, alertsReturn: returnTo })}`
    : '';
  const analysisLink = value
    ? value.kind === 'liquid'
      ? `/app/flota/consumo-liquidos?${new URLSearchParams({ vehicle: value.padron, liquid: String(value.metrics.liquid_id || ''), until: value.event_date, alertsReturn: returnTo })}`
      : value.kind === 'repeated'
        ? `/app/datos/salidas/repeticiones?${new URLSearchParams({ padron: value.padron, alertsReturn: returnTo })}`
        : value.kind === 'overdue' && value.metrics.target === 'mp'
          ? `/app/mantenimiento/programacion?${new URLSearchParams({ vehicle: value.padron, alertsReturn: returnTo })}`
          : busLink
    : '';

  async function save() {
    if (!value || saving || uncertain || !canWrite()) return;
    setSaving(true);
    setError(undefined);
    try {
      await alertsApi(`/${id}/acciones`, {
        method: 'POST',
        body: JSON.stringify({
          calculation_id: calculation,
          expected_version: value.version,
          status,
          comment,
        }),
      });
      await detail.refetch();
      setComment('');
      setStatus('reviewed');
      releaseDraft();
      saved();
    } catch (e) {
      setError(e instanceof Error ? e : new Error(String(e)));
    } finally {
      setSaving(false);
    }
  }
  return (
    <Modal
      title={value?.component ?? 'Alerta'}
      description={value ? `Padrón ${value.padron} · ${alertKinds[value.kind]}` : ''}
      open
      onClose={closeDetail}
      busy={saving}
      wide
      closeOnOutside
      returnFocusId={`alert-${id}`}
      className="sa-detail-modal"
    >
      {detail.error ? (
        <ErrorBox error={detail.error} retry={() => void detail.refetch()} />
      ) : !value ? (
        <Empty title="Cargando caso…" />
      ) : (
        <div className="sa-detail">
          <div className="sa-detail-state">
            <span className="sa-kind">{alertKinds[value.kind]}</span>
            <span
              className={`component-status ${value.status === 'pending' ? 'pending' : 'correct'}`}
            >
              {alertLabels[value.status]}
            </span>
          </div>
          <div className="sa-detail-hero">
            <span>
              {value.kind === 'overdue'
                ? 'Exceso de recorrido'
                : value.kind === 'liquid'
                  ? 'Consumo observado'
                  : value.kind === 'repeated'
                    ? value.metrics.case_type === 'QUOTA_EXCEEDED'
                      ? 'Cantidad observada'
                      : 'Recorrido entre salidas'
                    : 'Motivo del caso'}
            </span>
            <strong>
              {value.kind === 'overdue'
                ? `${metric(value.metrics.excess_km, true)} km`
                : value.kind === 'liquid'
                  ? `${metric(value.metrics.quantity_gallons)} GLN`
                  : value.kind === 'repeated'
                    ? value.metrics.case_type === 'QUOTA_EXCEEDED'
                      ? `${metric(value.metrics.quantity)} ${value.metrics.unit || ''}`
                      : `${metric(value.metrics.km_between, true)} km`
                    : String(value.metrics.reason || 'No cumple la compatibilidad declarada')}
            </strong>
          </div>
          {value.kind !== 'incompatibility' && (
            <p className="sa-detail-reference">
              {value.kind === 'overdue'
                ? `${metric(value.metrics.distance_km, true)} / ${metric(value.metrics.frequency_km, true)} km · ${metric(value.metrics.percent)}% de referencia`
                : value.kind === 'liquid'
                  ? `${metric(value.metrics.ratio)}× el promedio comparable · +${metric(value.metrics.difference_percent)}%`
                  : value.metrics.case_type === 'QUOTA_EXCEEDED'
                    ? `Cupo: ${metric(value.metrics.quota)} ${value.metrics.unit || ''}`
                    : `Referencia: ${metric(value.metrics.frequency_km, true)} km · ${metric(value.metrics.life_percent)}% de vida`}
            </p>
          )}
          <div className="sa-detail-context">
            <div>
              <span>Familia</span>
              <strong>{value.family || 'Sin dato'}</strong>
            </div>
            <div>
              <span>Fecha del evento</span>
              <strong>{date(value.event_date)}</strong>
            </div>
            <div>
              <span>Sistema</span>
              <strong>{value.system || 'Sin sistema'}</strong>
            </div>
          </div>
          {value.persists && <p className="notice warning">La condición persiste</p>}
          {value.condition_state === 'indeterminate' && (
            <p className="notice">Sin datos suficientes para confirmar la condición.</p>
          )}
          {value.condition_state === 'not_detected' && (
            <p className="notice">Ya no cumple el criterio de detección.</p>
          )}
          <div className="sa-links">
            <PartsLink href={busLink}>
              Abrir ficha del bus <ArrowUpRight size={15} aria-hidden="true" />
            </PartsLink>
            {value.subject_id && (
              <PartsLink href={componentLink}>
                Configurar componente <ArrowUpRight size={15} aria-hidden="true" />
              </PartsLink>
            )}
            {(value.kind === 'liquid' ||
              value.kind === 'repeated' ||
              (value.kind === 'overdue' && value.metrics.target === 'mp')) && (
              <PartsLink href={analysisLink}>
                {value.kind === 'liquid'
                  ? 'Consultar consumo'
                  : value.kind === 'repeated'
                    ? 'Investigar salidas'
                    : 'Abrir programación'}{' '}
                <ArrowUpRight size={15} aria-hidden="true" />
              </PartsLink>
            )}
          </div>
          {value.kind === 'incompatibility' && (
            <section>
              <h3>Condición evaluada</h3>
              <p>{value.codes.join(' · ')}</p>
              {(value.metrics.allowed_configurations as string[] | undefined)?.map((rule, i) => (
                <p key={i}>Permitido: {rule}</p>
              ))}
              {(value.metrics.excluded_configurations as string[] | undefined)?.map((rule, i) => (
                <p key={i}>No aplica: {rule}</p>
              ))}
              <ul>
                {Object.entries(
                  (value.metrics.attributes ?? {}) as Record<
                    string,
                    { value: string; label?: string }
                  >,
                ).map(([key, field]) => (
                  <li key={key}>
                    {field.label ?? key}: {field.value}
                  </li>
                ))}
              </ul>
            </section>
          )}
          {value.kind === 'liquid' && (
            <p>
              Promedio: {number(Number(value.metrics.reference_gallons))} GLN ·{' '}
              {number(Number(value.metrics.reference_count))} buses · últimos 15.000 km
            </p>
          )}
          <details onToggle={(e) => setEvidence(e.currentTarget.open)}>
            <summary>Ver salidas y evidencia</summary>
            {entries.error ? (
              <ErrorBox error={entries.error} retry={() => void entries.refetch()} />
            ) : entries.isPending ? (
              <p>Cargando evidencia…</p>
            ) : (
              <>
                {!entries.data.items.length && (
                  <p className="sa-caption">Sin salidas de evidencia en esta publicación.</p>
                )}
                <div className="sa-evidence">
                  {entries.data.items.map((entry, i) => (
                    <article key={i}>
                      <SiteLabels
                        sites={
                          Array.isArray(entry.sites)
                            ? (entry.sites as string[])
                            : typeof entry.site === 'string'
                              ? [entry.site]
                              : undefined
                        }
                      />
                      <strong>
                        {String(
                          entry.description ??
                            (entry.descriptions as string[] | undefined)?.join(' · ') ??
                            entry.component ??
                            value.component,
                        )}
                      </strong>
                      <span>
                        {date(String(entry.movement_date ?? entry.date ?? ''))} · OT{' '}
                        {String(entry.work_order ?? '—')}
                      </span>
                      <small>
                        {String(
                          entry.code ?? (entry.codes as string[] | undefined)?.join(' · ') ?? '',
                        )}{' '}
                        · {String(entry.quantity ?? '')} {String(entry.unit ?? '')}
                      </small>
                    </article>
                  ))}
                </div>
                {entries.data.total > 50 && (
                  <div className="sa-pagination">
                    <button
                      disabled={!offset || entries.isFetching}
                      onClick={() => setOffset(Math.max(offset - 50, 0))}
                    >
                      Anterior
                    </button>
                    <span>
                      {offset + 1}–{Math.min(offset + 50, entries.data.total)} de{' '}
                      {entries.data.total}
                    </span>
                    <button
                      disabled={offset + 50 >= entries.data.total || entries.isFetching}
                      onClick={() => setOffset(offset + 50)}
                    >
                      Siguiente
                    </button>
                  </div>
                )}
              </>
            )}
          </details>
          {canWrite() && (
            <section className="sa-attention">
              <h3>Atender alerta</h3>
              {uncertain && (
                <p className="notice" role="status">
                  El envío está bloqueado. Revisa el historial para comprobar si se guardó la
                  atención.
                </p>
              )}
              <label>
                Estado
                <select
                  aria-label="Estado de atención"
                  value={status}
                  onChange={(e) => setStatus(e.target.value as AlertStatus)}
                >
                  {Object.entries(alertLabels).map(([key, label]) => (
                    <option key={key} value={key}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Observación
                <textarea
                  aria-label="Observación"
                  value={comment}
                  onChange={(e) => setComment(e.target.value)}
                  placeholder={
                    ['resolved', 'dismissed'].includes(status)
                      ? 'Motivo obligatorio'
                      : 'Añadir observación'
                  }
                />
              </label>
              {error != null && (
                <>
                  <ErrorBox error={error} />
                  <button
                    className="text-button"
                    onClick={async () => {
                      try {
                        await refresh();
                        await client.invalidateQueries({
                          queryKey: ['operational-alert-detail', id],
                        });
                        if (!uncertain) setError(undefined);
                      } catch (cause) {
                        setError(cause instanceof Error ? cause : new Error(String(cause)));
                      }
                    }}
                  >
                    Actualizar caso y conservar comentario
                  </button>
                </>
              )}
              <button
                className="button primary"
                disabled={
                  saving ||
                  uncertain ||
                  (['resolved', 'dismissed'].includes(status) && !comment.trim())
                }
                onClick={() => void save()}
              >
                {saving ? 'Guardando…' : 'Guardar atención'}
              </button>
            </section>
          )}
          <section>
            <h3>Historial de atención</h3>
            {!value.history.length ? (
              <p className="sa-caption">Sin acciones registradas</p>
            ) : (
              value.history.map((action) => (
                <article className="sa-history" key={action.id}>
                  <strong>{alertLabels[action.status]}</strong>
                  <p>{action.comment}</p>
                  <small>
                    {action.actor} · {date(action.occurred_at, true)}
                  </small>
                </article>
              ))
            )}
          </section>
        </div>
      )}
    </Modal>
  );
}
