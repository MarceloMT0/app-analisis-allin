import { SiteLabels } from './SiteFilter';
import './styles/alerts.css';
import './styles/alerts-workspace.css';
import { searchHint, textSearch } from './textSearch';
import { useEffect, useMemo, useState } from 'react';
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

const alertSummaryKey = ['operational-alert-summary'] as const;

function alertAddress(location: string) {
  const params = new URL(location, window.location.origin).searchParams;
  const param = (key: string, fallback = '') => params.get(key) || fallback;
  return {
    location,
    settings: resolveRoute(location).view?.[0] === 'configuracion',
    pinned: param('alertsCalculation'),
    kind: param('kind'),
    view: param('view', 'active'),
    subject: param('subject'),
    search: param('query'),
    offset: offsetOf(params.get('offset')),
    selected: param('alert_case'),
    target: param('target'),
  };
}

type AlertAddress = ReturnType<typeof alertAddress>;

function updateAlertAddress(values: Record<string, string | null>, replace = false, force = false) {
  const next = new URLSearchParams(window.location.search);
  for (const [key, value] of Object.entries(values)) {
    if (value) next.set(key, value);
    else next.delete(key);
  }
  navigate(window.location.pathname + (next.size ? `?${next}` : ''), false, replace, force);
}

function filterAlertAddress(values: Record<string, string | null>) {
  updateAlertAddress({ ...values, offset: null, alert_case: null });
}

function availableCalculation(publication?: AlertSummary) {
  return publication?.available ? publication.calculation_id : null;
}

function useAlertPublication({ settings, pinned }: AlertAddress) {
  const latest = useQuery({
    queryKey: alertSummaryKey,
    queryFn: ({ signal }) => alertsApi<AlertSummary>('/resumen', { signal }),
    enabled: !settings,
    refetchOnWindowFocus: false,
  });
  const fixed = useQuery({
    queryKey: [...alertSummaryKey, pinned],
    queryFn: ({ signal }) =>
      alertsApi<AlertSummary>(`/resumen?calculation_id=${encodeURIComponent(pinned)}`, { signal }),
    enabled: Boolean(pinned) && !settings,
    refetchOnWindowFocus: false,
  });
  const currentId = availableCalculation(latest.data);
  useEffect(() => {
    if (!settings && !pinned && currentId)
      updateAlertAddress({ alertsCalculation: currentId }, true);
  }, [settings, pinned, currentId]);
  return { latest, fixed, active: pinned ? fixed : latest };
}

type AlertPublication = ReturnType<typeof useAlertPublication>;

function useAlertSearch(search: string) {
  const [debounced, setDebounced] = useState(search);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(search), 250);
    return () => clearTimeout(timer);
  }, [search]);
  return debounced;
}

function useAlertResults(address: AlertAddress, published?: AlertSummary) {
  const { pinned, view, kind, subject, target, offset, settings } = address;
  const search = useAlertSearch(address.search);
  const params = operationalAlertRequest({
    calculation: pinned,
    view,
    kind,
    subject,
    search,
    target,
    offset,
  });
  const query = useQuery({
    queryKey: ['operational-alerts', pinned, params],
    queryFn: ({ signal }) =>
      alertsApi<{ items: SevereAlert[]; total: number }>(`?${params}`, { signal }),
    enabled: Boolean(pinned) && Boolean(published?.available) && !settings,
    placeholderData: (previous, previousQuery) =>
      sameReadScope(previousQuery?.queryKey.at(-1), params) ? previous : undefined,
  });
  return { query, searchPending: address.search !== search };
}

type AlertResults = ReturnType<typeof useAlertResults>;

function useAlertRefresh(pinned: string, publication: AlertPublication, results: AlertResults) {
  const active = useViewActive();
  const client = useQueryClient();
  const { latest, fixed } = publication;

  async function refresh() {
    const next = await latest.refetch();
    if (!active.current) return;
    const calculation = availableCalculation(next.data);
    if (!calculation) return;
    if (calculation !== pinned) {
      updateAlertAddress({ alertsCalculation: calculation, offset: null, alert_case: null });
    } else {
      void fixed.refetch();
      void results.query.refetch();
    }
  }

  async function refreshCase() {
    const next = await latest.refetch();
    if (!active.current) return;
    if (next.error) throw next.error;
    const calculation = availableCalculation(next.data);
    if (!calculation || calculation === pinned) return;
    client.setQueryData([...alertSummaryKey, calculation], next.data);
    updateAlertAddress({ alertsCalculation: calculation, offset: null }, false, true);
  }

  function invalidateAttention() {
    void client.invalidateQueries({ queryKey: ['operational-alerts'] });
    void client.invalidateQueries({ queryKey: alertSummaryKey });
  }

  return { refresh, refreshCase, invalidateAttention };
}

type AlertRefresh = ReturnType<typeof useAlertRefresh>;

function AlertInboxHeading({ busy, onRefresh }: { busy: boolean; onRefresh: () => void }) {
  return (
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
        disabled={busy}
        onClick={() => requestNavigation(onRefresh)}
      >
        <RefreshCw size={18} aria-hidden="true" /> Actualizar datos
      </button>
    </header>
  );
}

function AlertPublicationNotice({
  pinned,
  latest,
  onRefresh,
}: {
  pinned: string;
  latest?: AlertSummary;
  onRefresh: () => void;
}) {
  if (!latest) return null;
  const { calculation_id: calculation, pending_update: pending, status } = latest;
  if (pinned && calculation && calculation !== pinned) {
    return (
      <button className="text-button" onClick={() => requestNavigation(onRefresh)}>
        Actualizar vista
      </button>
    );
  }
  const message = status || (pending ? 'Actualización pendiente' : '');
  return message ? <span className="sa-caption">{message}</span> : null;
}

function AlertInboxToolbar({
  published,
  pinned,
  latest,
  onRefresh,
}: {
  published: AlertSummary;
  pinned: string;
  latest?: AlertSummary;
  onRefresh: () => void;
}) {
  return (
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
      <AlertPublicationNotice pinned={pinned} latest={latest} onRefresh={onRefresh} />
    </div>
  );
}

function AlertKindCounts({ published, kind }: { published: AlertSummary; kind: string }) {
  return (
    <div className="sa-counts" aria-label="Casos por atender de toda la publicación">
      {Object.entries(alertKinds).map(([value, label]) => {
        const Icon = kindIcons[value as AlertKind];
        return (
          <button
            key={value}
            aria-pressed={kind === value}
            onClick={() => filterAlertAddress({ kind: kind === value ? null : value })}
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
  );
}

const quickAlertViews = [
  ['active', 'Por atender'],
  ['attended', 'Atendidas'],
  ['history', 'Historial'],
] as const;
const alertViews = [
  ['active', 'Por atender'],
  ['pending', 'Pendientes'],
  ['reviewed', 'Revisadas'],
  ['in_progress', 'En curso'],
  ['attended', 'Atendidas'],
  ['resolved', 'Resueltas'],
  ['dismissed', 'Descartadas'],
  ['history', 'Historial completo'],
] as const;

function changeAlertView(view: string) {
  filterAlertAddress({ view: view === 'active' ? null : view });
}

function AlertQuickViews({ view }: { view: string }) {
  return (
    <div className="sa-quick" aria-label="Vistas rápidas">
      {quickAlertViews.map(([value, label]) => (
        <button
          key={value}
          className="button secondary"
          aria-pressed={view === value}
          onClick={() => changeAlertView(value)}
        >
          {label}
        </button>
      ))}
    </div>
  );
}

type AlertComponentSearch = {
  search: string;
  setSearch: (value: string) => void;
};

function AlertComponentFilter({
  components,
  subject,
  search,
  setSearch,
}: AlertComponentSearch & { components: AlertSummary['components']; subject: string }) {
  const matches = useMemo(
    () => (search ? textSearch(search, { words: true, ignoreAccents: true }) : null),
    [search],
  );
  return (
    <div className="sa-component-filter">
      <label>
        Componente
        <select
          value={subject}
          onChange={(event) => filterAlertAddress({ subject: event.target.value || null })}
        >
          <option value="">Todos</option>
          {components.map((component) => (
            <option
              key={component.id}
              value={component.id}
              hidden={
                component.id !== subject &&
                Boolean(matches && !matches(`${component.component} ${component.system}`))
              }
            >
              {component.component}
              {component.system ? ` · ${component.system}` : ''}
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
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
      </details>
    </div>
  );
}

function AlertInboxFilters({
  address,
  components,
  componentSearch,
}: {
  address: AlertAddress;
  components: AlertSummary['components'];
  componentSearch: AlertComponentSearch;
}) {
  function clear() {
    componentSearch.setSearch('');
    filterAlertAddress({ kind: null, subject: null, query: null, target: null, view: null });
  }
  return (
    <div className="sa-filters">
      <label>
        Buscar
        <span className="sa-search">
          <Search size={18} aria-hidden="true" />
          <input
            placeholder="Padrón, código, descripción u OT"
            title={searchHint}
            value={address.search}
            onChange={(event) => filterAlertAddress({ query: event.target.value || null })}
          />
        </span>
      </label>
      <AlertComponentFilter
        components={components}
        subject={address.subject}
        {...componentSearch}
      />
      <label>
        Mostrar
        <select value={address.view} onChange={(event) => changeAlertView(event.target.value)}>
          {alertViews.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <button className="text-button" onClick={clear}>
        Limpiar
      </button>
    </div>
  );
}

function AlertInboxPanel({
  address,
  components,
  componentSearch,
  results,
}: {
  address: AlertAddress;
  components: AlertSummary['components'];
  componentSearch: AlertComponentSearch;
  results: AlertResults;
}) {
  return (
    <section className="sa-panel">
      <AlertQuickViews view={address.view} />
      <AlertInboxFilters
        address={address}
        components={components}
        componentSearch={componentSearch}
      />
      {address.target === 'mp' && (
        <p className="sa-caption">
          Mantenimientos preventivos{' '}
          <button className="text-button" onClick={() => filterAlertAddress({ target: null })}>
            Mostrar todos los casos
          </button>
        </p>
      )}
      <OperationalAlertResults
        query={results.query}
        offset={address.offset}
        searchPending={results.searchPending}
        onOpen={(id) => updateAlertAddress({ alert_case: id })}
        onPage={(value) => updateAlertAddress({ offset: String(value), alert_case: null })}
      />
    </section>
  );
}

function AlertPublicationFailure({
  error,
  retry,
  pinned,
}: {
  error: Error;
  retry: () => void;
  pinned: string;
}) {
  return (
    <>
      <ErrorBox error={error} retry={retry} />
      {pinned && (
        <button
          className="button secondary"
          onClick={() =>
            updateAlertAddress({ alertsCalculation: null, alert_case: null, offset: null })
          }
        >
          Abrir versión actual
        </button>
      )}
    </>
  );
}

function SelectedAlert({ address, actions }: { address: AlertAddress; actions: AlertRefresh }) {
  const { selected, pinned, location } = address;
  if (!selected || !pinned) return null;
  return (
    <AlertDetail
      key={selected}
      id={selected}
      calculation={pinned}
      returnTo={location}
      refresh={actions.refreshCase}
      close={() => updateAlertAddress({ alert_case: null }, false, true)}
      saved={actions.invalidateAttention}
    />
  );
}

function AlertInboxBody({
  address,
  publication,
  results,
  componentSearch,
  actions,
}: {
  address: AlertAddress;
  publication: AlertPublication;
  results: AlertResults;
  componentSearch: AlertComponentSearch;
  actions: AlertRefresh;
}) {
  const { active, latest } = publication;
  const published = active.data;
  if (active.error)
    return (
      <AlertPublicationFailure
        error={active.error}
        retry={() => void active.refetch()}
        pinned={address.pinned}
      />
    );
  if (!published) return <Empty title="Cargando alertas…" />;
  if (!published.available) return <Empty title={published.status || 'Pendiente de cálculo'} />;
  return (
    <>
      <AlertInboxToolbar
        published={published}
        pinned={address.pinned}
        latest={latest.data}
        onRefresh={() => void actions.refresh()}
      />
      {latest.error && <ErrorBox error={latest.error} retry={() => void latest.refetch()} />}
      <AlertKindCounts published={published} kind={address.kind} />
      <AlertInboxPanel
        address={address}
        components={published.components}
        componentSearch={componentSearch}
        results={results}
      />
      <SelectedAlert address={address} actions={actions} />
    </>
  );
}

export function OperationalAlerts() {
  const address = alertAddress(useLocation());
  const [search, setSearch] = useState('');
  const publication = useAlertPublication(address);
  const results = useAlertResults(address, publication.active.data);
  const actions = useAlertRefresh(address.pinned, publication, results);
  if (address.settings) return <AlertConfiguration />;
  return (
    <section className="severe-alerts sa-workspace">
      <AlertInboxHeading
        busy={publication.latest.isFetching || publication.fixed.isFetching}
        onRefresh={() => void actions.refresh()}
      />
      <AlertsNavigation />
      <AlertInboxBody
        address={address}
        publication={publication}
        results={results}
        componentSearch={{ search, setSearch }}
        actions={actions}
      />
    </section>
  );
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

function alertAttentionState(status: AlertStatus, comment: string, saving: boolean, error?: Error) {
  const uncertain = error instanceof ApiError && error.uncertain;
  const needsComment = status === 'resolved' || status === 'dismissed';
  return {
    uncertain,
    needsComment,
    blocked: saving || uncertain || (needsComment && !comment.trim()),
  };
}

function useAlertAttention(props: AlertDetailProps, detail: AlertDetailQuery) {
  const { id, calculation, saved, refresh } = props;
  const client = useQueryClient();
  const [status, setStatus] = useState<AlertStatus>('reviewed');
  const [comment, setComment] = useState('');
  const [error, setError] = useState<Error>();
  const [saving, setSaving] = useState(false);
  const releaseDraft = useDraft(!!comment.trim() || status !== 'reviewed');
  const state = alertAttentionState(status, comment, saving, error);

  async function save() {
    if (!detail.data || state.blocked || !canWrite()) return;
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
      if (!state.uncertain) setError(undefined);
    } catch (cause) {
      setError(alertError(cause));
    }
  }

  return { status, setStatus, comment, setComment, saving, ...state, error, save, refreshCase };
}

type AlertAttentionDraft = ReturnType<typeof useAlertAttention>;

function AlertAttention({ attention }: { attention: AlertAttentionDraft }) {
  const {
    status,
    setStatus,
    comment,
    setComment,
    saving,
    uncertain,
    needsComment,
    blocked,
    error,
    save,
    refreshCase,
  } = attention;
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
      <button className="button primary" disabled={blocked} onClick={() => void save()}>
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
