import { SiteLabels } from './SiteFilter';
import './styles/alerts.css';
import './styles/alerts-workspace.css';
import { searchHint } from './textSearch';
import { useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ArrowUpRight,
  Bell,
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
import { sameReadScope } from './queryFilters';
import {
  alertsApi,
  alertKinds,
  type AlertKind,
  type AlertSummary,
  type SevereAlert,
  type SevereAlertDetail,
} from './alertsApi';
import { AlertConfiguration } from './AlertConfiguration';
import { AlertAttentionBadge, OperationalAlertResults } from './OperationalAlertResults';
import { alertDetailMetric } from './operationalAlertMetrics';
import { operationalAlertRequest } from './operationalAlertRequest';

function AlertMetricDetails({ item }: { item: SevereAlert }) {
  const metric = alertDetailMetric(item);
  return (
    <>
      <div className="sa-detail-hero">
        <span>{metric.label}</span>
        <strong>{metric.observed}</strong>
      </div>
      {metric.reference && <p className="sa-detail-reference">{metric.reference}</p>}
    </>
  );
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
  const params = operationalAlertRequest({
    calculation: pinned,
    view,
    kind,
    subject,
    search: debounced,
    target,
    offset,
  });
  const list = useQuery({
    queryKey: ['operational-alerts', pinned, params],
    queryFn: ({ signal }) =>
      alertsApi<{ items: SevereAlert[]; total: number }>(`?${params}`, { signal }),
    enabled: !!pinned && !!published?.available && !settings,
    placeholderData: (previous, previousQuery) =>
      sameReadScope(previousQuery?.queryKey.at(-1), params) ? previous : undefined,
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
            <OperationalAlertResults
              query={list}
              offset={offset}
              searchPending={search !== debounced}
              onOpen={(id) => update({ alert_case: id })}
              onPage={(value) => update({ offset: String(value), alert_case: null })}
            />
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

type AlertDetailProps = {
  id: string;
  calculation: string;
  close: () => void;
  saved: () => void;
  refresh: () => Promise<void>;
  returnTo: string;
};

type EvidenceEntry = Record<string, unknown>;
const evidencePageSize = 50;

function useAlertDetail(id: string, calculation: string) {
  return useQuery({
    queryKey: ['operational-alert-detail', id, calculation],
    queryFn: ({ signal }) =>
      alertsApi<SevereAlertDetail>(`/${id}?calculation_id=${calculation}`, { signal }),
  });
}

function useAlertEvidence(id: string, calculation: string) {
  const [open, setOpen] = useState(false);
  const [page, setPage] = useState({ calculation, offset: 0 });
  const offset = page.calculation === calculation ? page.offset : 0;
  useEffect(() => {
    setPage((previous) =>
      previous.calculation === calculation ? previous : { calculation, offset: 0 },
    );
  }, [calculation]);
  const query = useQuery({
    queryKey: ['operational-alert-evidence', id, calculation, offset],
    queryFn: ({ signal }) =>
      alertsApi<{ items: EvidenceEntry[]; total: number }>(
        `/${id}/evidencia?calculation_id=${calculation}&offset=${offset}`,
        { signal },
      ),
    enabled: open,
  });
  return {
    open,
    setOpen,
    offset,
    setOffset: (offset: number) => setPage({ calculation, offset }),
    query,
  };
}

type AlertEvidence = ReturnType<typeof useAlertEvidence>;
type AlertDetailQuery = ReturnType<typeof useAlertDetail>;

function alertError(cause: unknown) {
  return cause instanceof Error ? cause : new Error(String(cause));
}

function useAlertAttention(props: AlertDetailProps, detail: AlertDetailQuery) {
  const { id, calculation, saved, refresh } = props;
  const client = useQueryClient();
  const [status, setStatus] = useState<AlertStatus>('reviewed');
  const [comment, setComment] = useState('');
  const [error, setError] = useState<Error>();
  const [saving, setSaving] = useState(false);
  const releaseDraft = useDraft(!!comment.trim() || status !== 'reviewed');
  const uncertain = error instanceof ApiError && error.uncertain;

  async function save() {
    if (!detail.data || saving || uncertain || !canWrite()) return;
    setSaving(true);
    setError(undefined);
    try {
      await alertsApi(`/${id}/acciones`, {
        method: 'POST',
        body: JSON.stringify({
          calculation_id: calculation,
          expected_version: detail.data.version,
          status,
          comment,
        }),
      });
      await detail.refetch();
      setComment('');
      setStatus('reviewed');
      releaseDraft();
      saved();
    } catch (cause) {
      setError(alertError(cause));
    } finally {
      setSaving(false);
    }
  }

  async function refreshCase() {
    try {
      await refresh();
      await client.invalidateQueries({ queryKey: ['operational-alert-detail', id] });
      if (!uncertain) setError(undefined);
    } catch (cause) {
      setError(alertError(cause));
    }
  }

  return { status, setStatus, comment, setComment, saving, uncertain, error, save, refreshCase };
}

type AlertAttentionDraft = ReturnType<typeof useAlertAttention>;

function AlertAttention({ attention }: { attention: AlertAttentionDraft }) {
  const { status, setStatus, comment, setComment, saving, uncertain, error, save, refreshCase } =
    attention;
  const needsComment = status === 'resolved' || status === 'dismissed';
  return (
    <section className="sa-attention">
      <h3>Atender alerta</h3>
      {uncertain && (
        <p className="notice" role="status">
          El envío está bloqueado. Revisa el historial para comprobar si se guardó la atención.
        </p>
      )}
      <label>
        Estado
        <select
          aria-label="Estado de atención"
          value={status}
          onChange={(event) => setStatus(event.target.value as AlertStatus)}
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
          onChange={(event) => setComment(event.target.value)}
          placeholder={needsComment ? 'Motivo obligatorio' : 'Añadir observación'}
        />
      </label>
      {error != null && (
        <>
          <ErrorBox error={error} />
          <button className="text-button" onClick={() => void refreshCase()}>
            Actualizar caso y conservar comentario
          </button>
        </>
      )}
      <button
        className="button primary"
        disabled={saving || uncertain || (needsComment && !comment.trim())}
        onClick={() => void save()}
      >
        {saving ? 'Guardando…' : 'Guardar atención'}
      </button>
    </section>
  );
}

function AlertHistory({ history }: { history: SevereAlertDetail['history'] }) {
  return (
    <section>
      <h3>Historial de atención</h3>
      {history.length ? (
        history.map((action) => (
          <article className="sa-history" key={action.id}>
            <strong>{alertLabels[action.status]}</strong>
            <p>{action.comment}</p>
            <small>
              {action.actor} · {date(action.occurred_at, true)}
            </small>
          </article>
        ))
      ) : (
        <p className="sa-caption">Sin acciones registradas</p>
      )}
    </section>
  );
}

function alertAnalysisLink(value: SevereAlert, alertsReturn: string) {
  const vehicle = value.padron;
  switch (value.kind) {
    case 'liquid':
      return {
        label: 'Consultar consumo',
        href: `/app/flota/consumo-liquidos?${new URLSearchParams({
          vehicle,
          liquid: String(value.metrics.liquid_id || ''),
          until: value.event_date,
          alertsReturn,
        })}`,
      };
    case 'repeated':
      return {
        label: 'Investigar salidas',
        href: `/app/datos/salidas/repeticiones?${new URLSearchParams({ padron: vehicle, alertsReturn })}`,
      };
    case 'overdue':
      if (value.metrics.target === 'mp') {
        return {
          label: 'Abrir programación',
          href: `/app/mantenimiento/programacion?${new URLSearchParams({ vehicle, alertsReturn })}`,
        };
      }
      return undefined;
    default:
      return undefined;
  }
}

function AlertLinks({ value, returnTo }: { value: SevereAlert; returnTo: string }) {
  const returnParams = new URLSearchParams({ alertsReturn: returnTo });
  const busLink = `/app/flota/vehiculos/${encodeURIComponent(value.padron)}?${returnParams}`;
  const componentParams = new URLSearchParams({
    entity_component: value.component,
    entity_system: value.system,
    alertsReturn: returnTo,
  });
  const analysis = alertAnalysisLink(value, returnTo);
  return (
    <div className="sa-links">
      <PartsLink href={busLink}>
        Abrir ficha del bus <ArrowUpRight size={15} aria-hidden="true" />
      </PartsLink>
      {value.subject_id && (
        <PartsLink href={`/app/catalogo/componentes/detalle?${componentParams}`}>
          Configurar componente <ArrowUpRight size={15} aria-hidden="true" />
        </PartsLink>
      )}
      {analysis && (
        <PartsLink href={analysis.href}>
          {analysis.label} <ArrowUpRight size={15} aria-hidden="true" />
        </PartsLink>
      )}
    </div>
  );
}

function IncompatibilityCondition({ value }: { value: SevereAlert }) {
  const fields = (value.metrics.attributes ?? {}) as Record<
    string,
    { value: string; label?: string }
  >;
  return (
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
        {Object.entries(fields).map(([key, field]) => (
          <li key={key}>
            {field.label ?? key}: {field.value}
          </li>
        ))}
      </ul>
    </section>
  );
}

function AlertKindDetails({ value }: { value: SevereAlert }) {
  if (value.kind === 'incompatibility') return <IncompatibilityCondition value={value} />;
  if (value.kind !== 'liquid') return null;
  return (
    <p>
      Promedio: {number(Number(value.metrics.reference_gallons))} GLN ·{' '}
      {number(Number(value.metrics.reference_count))} buses · últimos 15.000 km
    </p>
  );
}

function AlertContext({ value }: { value: SevereAlert }) {
  return (
    <>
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
    </>
  );
}

function evidenceSites(entry: EvidenceEntry) {
  if (Array.isArray(entry.sites)) return entry.sites as string[];
  return typeof entry.site === 'string' ? [entry.site] : undefined;
}

function evidenceLabel(single: unknown, multiple: unknown) {
  return single ?? (Array.isArray(multiple) ? multiple.join(' · ') : undefined);
}

function EvidenceMovement({ entry }: { entry: EvidenceEntry }) {
  const movementDate = String(entry.movement_date ?? entry.date ?? '');
  const order = String(entry.work_order ?? '—');
  return (
    <span>
      {date(movementDate)} · OT {order}
    </span>
  );
}

function AlertEvidenceEntry({ entry, component }: { entry: EvidenceEntry; component: string }) {
  const description =
    evidenceLabel(entry.description, entry.descriptions) ?? entry.component ?? component;
  const code = evidenceLabel(entry.code, entry.codes) ?? '';
  return (
    <article>
      <SiteLabels sites={evidenceSites(entry)} />
      <strong>{String(description)}</strong>
      <EvidenceMovement entry={entry} />
      <small>
        {String(code)} · {String(entry.quantity ?? '')} {String(entry.unit ?? '')}
      </small>
    </article>
  );
}

function AlertEvidencePager({
  offset,
  total,
  fetching,
  onPage,
}: {
  offset: number;
  total: number;
  fetching: boolean;
  onPage: (offset: number) => void;
}) {
  const end = offset + evidencePageSize;
  if (total <= evidencePageSize) return null;
  return (
    <div className="sa-pagination">
      <button
        disabled={!offset || fetching}
        onClick={() => onPage(Math.max(offset - evidencePageSize, 0))}
      >
        Anterior
      </button>
      <span>
        {offset + 1}–{Math.min(end, total)} de {total}
      </span>
      <button disabled={end >= total || fetching} onClick={() => onPage(end)}>
        Siguiente
      </button>
    </div>
  );
}

function AlertEvidencePage({
  component,
  evidence,
}: {
  component: string;
  evidence: AlertEvidence;
}) {
  const { query, offset, setOffset } = evidence;
  if (query.error) return <ErrorBox error={query.error} retry={() => void query.refetch()} />;
  if (query.isPending) return <p>Cargando evidencia…</p>;
  return (
    <>
      {!query.data.items.length && (
        <p className="sa-caption">Sin salidas de evidencia en esta publicación.</p>
      )}
      <div className="sa-evidence">
        {query.data.items.map((entry, index) => (
          <AlertEvidenceEntry entry={entry} component={component} key={index} />
        ))}
      </div>
      <AlertEvidencePager
        offset={offset}
        total={query.data.total}
        fetching={query.isFetching}
        onPage={setOffset}
      />
    </>
  );
}

function AlertEvidenceSection({
  component,
  evidence,
}: {
  component: string;
  evidence: AlertEvidence;
}) {
  return (
    <details open={evidence.open} onToggle={(event) => evidence.setOpen(event.currentTarget.open)}>
      <summary>Ver salidas y evidencia</summary>
      <AlertEvidencePage component={component} evidence={evidence} />
    </details>
  );
}

function AlertDetailBody({
  detail,
  evidence,
  attention,
  returnTo,
}: {
  detail: AlertDetailQuery;
  evidence: AlertEvidence;
  attention: AlertAttentionDraft;
  returnTo: string;
}) {
  if (detail.error) return <ErrorBox error={detail.error} retry={() => void detail.refetch()} />;
  const value = detail.data;
  if (!value) return <Empty title="Cargando caso…" />;
  return (
    <div className="sa-detail">
      <div className="sa-detail-state">
        <span className="sa-kind">{alertKinds[value.kind]}</span>
        <AlertAttentionBadge status={value.status} />
      </div>
      <AlertMetricDetails item={value} />
      <AlertContext value={value} />
      <AlertLinks value={value} returnTo={returnTo} />
      <AlertKindDetails value={value} />
      <AlertEvidenceSection component={value.component} evidence={evidence} />
      {canWrite() && <AlertAttention attention={attention} />}
      <AlertHistory history={value.history} />
    </div>
  );
}

function AlertDetail(props: AlertDetailProps) {
  const { id, calculation, returnTo, close } = props;
  const detail = useAlertDetail(id, calculation);
  const evidence = useAlertEvidence(id, calculation);
  const attention = useAlertAttention(props, detail);
  const value = detail.data;
  return (
    <Modal
      title={value?.component ?? 'Alerta'}
      description={value ? `Padrón ${value.padron} · ${alertKinds[value.kind]}` : ''}
      open
      onClose={() => {
        if (!attention.saving) requestNavigation(close);
      }}
      busy={attention.saving}
      wide
      closeOnOutside
      returnFocusId={`alert-${id}`}
      className="sa-detail-modal"
    >
      <AlertDetailBody
        detail={detail}
        evidence={evidence}
        attention={attention}
        returnTo={returnTo}
      />
    </Modal>
  );
}
