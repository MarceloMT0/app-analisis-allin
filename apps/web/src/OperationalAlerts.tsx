import './styles/alerts.css';
import { useEffect, useState } from 'react';
import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query';
import { Bell, ChevronRight, Info } from 'lucide-react';
import { alertLabels, date, number, type AlertStatus } from './api';
import { canWrite } from './session';
import { Empty, ErrorBox, Modal } from './ui';
import { navigate, resolveRoute, useLocation, useViewState } from './navigation';
import {
  alertsApi,
  alertKinds,
  type AlertKind,
  type AlertSummary,
  type SevereAlert,
  type SevereAlertDetail,
} from './alertsApi';
import { AlertConfiguration } from './AlertConfiguration';

function metricsText(item: SevereAlert) {
  const m = item.metrics;
  if (item.kind === 'overdue')
    return `${number(Number(m.distance_km))} / ${number(Number(m.frequency_km))} km · ${number(Math.round(Number(m.percent) * 10) / 10)}% · exceso ${number(Number(m.excess_km))} km`;
  if (item.kind === 'liquid')
    return `${number(Number(m.quantity_gallons))} GLN · ${number(Math.round(Number(m.ratio) * 100) / 100)}× el promedio ${m.reference_scope === 'family' ? 'familiar' : 'de flota'} · +${number(Number(m.difference_percent))}%`;
  if (item.kind === 'repeated')
    return m.case_type === 'QUOTA_EXCEEDED'
      ? `${number(Number(m.quantity))} ${m.unit} · cupo ${number(Number(m.quota))}`
      : `${number(Number(m.km_between))} / ${number(Number(m.frequency_km))} km · ${number(Math.round(Number(m.life_percent) * 10) / 10)}% de vida`;
  return String(m.reason ?? 'No cumple la compatibilidad declarada');
}

export function OperationalAlerts() {
  const client = useQueryClient();
  const route = resolveRoute(useLocation());
  const summary = useQuery({
    queryKey: ['operational-alert-summary'],
    queryFn: ({ signal }) => alertsApi<AlertSummary>('/resumen', { signal }),
  });
  const [published, setPublished] = useState<AlertSummary | null>(null);
  useEffect(() => {
    if (
      summary.data &&
      (!published?.available || published.calculation_id === summary.data.calculation_id)
    )
      setPublished(summary.data);
  }, [summary.data, published?.available]);
  const [kind, setKind] = useViewState('kind', '');
  const [view, setView] = useViewState('view', 'active');
  const [subject, setSubject] = useViewState('subject', '');
  const [search, setSearch] = useViewState('query', '');
  const [debounced, setDebounced] = useState(search);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(search), 250);
    return () => clearTimeout(timer);
  }, [search]);
  const [offset, setOffset] = useViewState('offset', 0);
  const [selected, setSelected] = useViewState('alert_case', '');
  const target = new URLSearchParams(useLocation().split('?')[1]).get('target') ?? '';
  const params = new URLSearchParams({
    calculation_id: published?.calculation_id ?? '',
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
    queryKey: ['operational-alerts', params.toString()],
    queryFn: ({ signal }) =>
      alertsApi<{ items: SevereAlert[]; total: number }>(`?${params}`, { signal }),
    enabled: !!published?.available && route.view?.[0] !== 'configuracion',
    placeholderData: keepPreviousData,
  });
  const changed = summary.data?.calculation_id !== published?.calculation_id;
  if (route.view?.[0] === 'configuracion') return <AlertConfiguration />;
  if (summary.error) return <ErrorBox error={summary.error} retry={() => void summary.refetch()} />;
  if (!published) return <Empty title="Cargando alertas…" />;
  if (!published.available) return <Empty title={published.status ?? 'Pendiente de cálculo'} />;
  function changeFilter(run: () => void) {
    setOffset(0);
    run();
  }
  return (
    <section className="severe-alerts">
      <div className="sa-toolbar">
        <span className="sa-caption">Datos al {date(published.cutoff)}</span>
        <span
          title={`Solo casos severos con datos suficientes. ${published.indeterminate} evaluaciones pendientes de datos.`}
        >
          <Info size={15} />
        </span>
        {changed ? (
          <button
            className="text-button"
            onClick={() => {
              setPublished(summary.data ?? published);
              setOffset(0);
            }}
          >
            Actualizar vista
          </button>
        ) : summary.data?.status || summary.data?.pending_update ? (
          <span className="sa-caption">{summary.data.status ?? 'Actualización pendiente'}</span>
        ) : null}
      </div>
      <div className="sa-counts">
        {Object.entries(alertKinds).map(([value, label]) => (
          <button
            key={value}
            aria-pressed={kind === value}
            onClick={() => changeFilter(() => setKind(kind === value ? '' : value))}
          >
            <span>{label}</span>
            <strong>{number(published.counts[value as AlertKind] ?? 0)}</strong>
          </button>
        ))}
      </div>
      <div className="sa-filters">
        <label>
          Buscar
          <input
            placeholder="Padrón, código, descripción u OT"
            value={search}
            onChange={(e) => changeFilter(() => setSearch(e.target.value))}
          />
        </label>
        <label>
          Componente
          <select value={subject} onChange={(e) => changeFilter(() => setSubject(e.target.value))}>
            <option value="">Todos</option>
            {published.components.map((c) => (
              <option key={c.id} value={c.id}>
                {c.component} · {c.system}
              </option>
            ))}
          </select>
        </label>
        <label>
          Mostrar
          <select value={view} onChange={(e) => changeFilter(() => setView(e.target.value))}>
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
        {(kind || subject || search || target || view !== 'active') && (
          <button className="text-button" onClick={() => navigate('/app/alertas/bandeja')}>
            Limpiar
          </button>
        )}
      </div>
      {list.error ? (
        <ErrorBox error={list.error} retry={() => void list.refetch()} />
      ) : list.isPending ? (
        <Empty title="Cargando casos…" />
      ) : !list.data?.items.length ? (
        <Empty title="Sin alertas con estos filtros" />
      ) : (
        <div className="sa-list" aria-busy={list.isFetching}>
          {list.data.items.map((item) => (
            <button
              className="sa-row"
              key={item.id}
              disabled={list.isPlaceholderData || changed}
              onClick={() => setSelected(item.id)}
            >
              <Bell size={18} aria-hidden="true" />
              <div>
                <strong>{item.component}</strong>
                <span>
                  Padrón {item.padron} · {item.family}
                </span>
                <small>{item.codes.join(' · ')}</small>
              </div>
              <div>
                <span className="sa-kind">{alertKinds[item.kind]}</span>
                <strong>{metricsText(item)}</strong>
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
                {item.condition_state === 'not_detected' && <small>Ya no cumple el criterio</small>}
              </div>
              <ChevronRight size={18} />
            </button>
          ))}
        </div>
      )}
      {!!list.data?.total && (
        <div className="sa-pagination">
          <button
            className="button secondary"
            disabled={!offset || list.isFetching}
            onClick={() => setOffset(Math.max(offset - 25, 0))}
          >
            Anterior
          </button>
          <span>
            {offset + 1}–{Math.min(offset + 25, list.data.total)} de {number(list.data.total)}
          </span>
          <button
            className="button secondary"
            disabled={offset + 25 >= list.data.total || list.isFetching}
            onClick={() => setOffset(offset + 25)}
          >
            Siguiente
          </button>
        </div>
      )}
      {selected && (
        <AlertDetail
          id={selected}
          calculation={published.calculation_id!}
          refresh={async () => {
            const next = await summary.refetch();
            if (next.data?.available) setPublished(next.data);
          }}
          close={() => setSelected('')}
          saved={() => {
            void client.invalidateQueries({ queryKey: ['operational-alerts'] });
            void client.invalidateQueries({ queryKey: ['operational-alert-summary'] });
          }}
        />
      )}
    </section>
  );
}

function AlertDetail({
  id,
  calculation,
  close,
  saved,
  refresh,
}: {
  id: string;
  calculation: string;
  close: () => void;
  saved: () => void;
  refresh: () => Promise<void>;
}) {
  const client = useQueryClient();
  const detail = useQuery({
    queryKey: ['operational-alert-detail', id, calculation],
    queryFn: ({ signal }) =>
      alertsApi<SevereAlertDetail>(`/${id}?calculation_id=${calculation}`, { signal }),
  });
  const [evidence, setEvidence] = useState(false);
  const [offset, setOffset] = useState(0);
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
  async function save() {
    if (!value) return;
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
      onClose={close}
    >
      {detail.error ? (
        <ErrorBox error={detail.error} />
      ) : !value ? (
        <Empty title="Cargando caso…" />
      ) : (
        <div className="sa-detail">
          <strong className="sa-detail-metric">{metricsText(value)}</strong>
          {value.persists && <p className="notice warning">La condición persiste</p>}
          <div className="sa-links">
            <a href={`/app/ficha/vehiculos/${encodeURIComponent(value.padron)}`}>Vehículo ↗</a>
            {value.subject_id && (
              <a
                href={`/app/componentes/controlados?edit_component=${encodeURIComponent(value.component)}`}
              >
                Componente ↗
              </a>
            )}
            <a
              href={
                value.kind === 'liquid'
                  ? `/app/ficha/consumo-liquidos?vehicle=${encodeURIComponent(value.padron)}&liquid=${encodeURIComponent(String(value.metrics.liquid_id))}&until=${value.event_date}`
                  : `/app/analisis/salidas-repetidas?padron=${encodeURIComponent(value.padron)}`
              }
            >
              Consultar análisis ↗
            </a>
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
              <ErrorBox error={entries.error} />
            ) : entries.isPending ? (
              <p>Cargando evidencia…</p>
            ) : (
              <>
                <div className="sa-evidence">
                  {entries.data.items.map((entry, i) => (
                    <article key={i}>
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
                    <button disabled={!offset} onClick={() => setOffset(Math.max(offset - 50, 0))}>
                      Anterior
                    </button>
                    <span>
                      {offset + 1}–{Math.min(offset + 50, entries.data.total)} de{' '}
                      {entries.data.total}
                    </span>
                    <button
                      disabled={offset + 50 >= entries.data.total}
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
                      await refresh();
                      await client.invalidateQueries({
                        queryKey: ['operational-alert-detail', id],
                      });
                    }}
                  >
                    Actualizar caso y conservar comentario
                  </button>
                </>
              )}
              <button
                className="button primary"
                disabled={saving || (['resolved', 'dismissed'].includes(status) && !comment.trim())}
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
