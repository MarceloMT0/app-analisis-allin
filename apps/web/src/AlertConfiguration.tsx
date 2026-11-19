import { useState } from 'react';
import { RefreshCw, SlidersHorizontal } from 'lucide-react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  alertsApi,
  alertKinds,
  type AlertKind,
  type AlertSettings,
  type AlertSimulation,
  type AlertThresholds,
} from './alertsApi';
import { canWrite } from './session';
import { Empty, ErrorBox } from './ui';
import { ApiError, number } from './api';
import { AlertsNavigation } from './AlertsNavigation';
import { useDraft } from './NavigationGuard';
import { requestNavigation } from './navigationBlocker';
import { navigate, useLocation } from './navigation';

export function AlertConfiguration() {
  const client = useQueryClient();
  const settings = useQuery({
    queryKey: ['operational-alert-settings'],
    queryFn: ({ signal }) => alertsApi<AlertSettings>('/configuracion', { signal }),
  });
  const location = useLocation();
  const subject = new URLSearchParams(location.split('?')[1]).get('alertSubject') || '';
  function setSubject(value: string) {
    const params = new URLSearchParams(window.location.search);
    if (value) params.set('alertSubject', value);
    else params.delete('alertSubject');
    navigate(window.location.pathname + (params.size ? `?${params}` : ''), false);
  }
  const [epoch, setEpoch] = useState(0);
  return (
    <section className="severe-alerts sa-workspace sa-settings-workspace">
      <header className="page-heading">
        <div className="page-title-group">
          <span className="page-title-icon">
            <SlidersHorizontal size={26} aria-hidden="true" />
          </span>
          <div>
            <h1>Criterios de severidad</h1>
            <p>Ajusta los umbrales y revisa su efecto antes de guardarlos.</p>
          </div>
        </div>
        <button
          className="button secondary"
          disabled={settings.isFetching}
          onClick={() =>
            requestNavigation(() => {
              void settings.refetch();
            })
          }
        >
          <RefreshCw size={18} aria-hidden="true" /> Actualizar datos
        </button>
      </header>
      <AlertsNavigation settings />
      {settings.error ? (
        <ErrorBox error={settings.error} retry={() => void settings.refetch()} />
      ) : !settings.data ? (
        <Empty title="Cargando configuración…" />
      ) : subject && !settings.data.components.some((c) => c.id === subject) ? (
        <Empty title="Componente no disponible">
          <button className="text-button" onClick={() => setSubject('')}>
            Abrir configuración general
          </button>
        </Empty>
      ) : (
        <>
          <div className="sa-panel sa-settings-scope">
            <label className="sa-scope">
              Aplicar a
              <select
                value={subject}
                onChange={(e) => {
                  const value = e.target.value;
                  setSubject(value);
                }}
              >
                <option value="">Configuración general</option>
                {settings.data.components.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.component} · {c.system}
                  </option>
                ))}
              </select>
            </label>
            <p className="sa-caption">Los cambios requieren previsualización y motivo.</p>
          </div>
          <SettingsEditor
            key={`${subject}:${epoch}`}
            subject={subject}
            settings={settings.data}
            reload={async () => {
              const next = await settings.refetch();
              if (next.error) throw next.error;
              return next.data!;
            }}
            saved={() => {
              void client
                .invalidateQueries({ queryKey: ['operational-alert-settings'] })
                .then(() => setEpoch((e) => e + 1));
              void client.invalidateQueries({ queryKey: ['operational-alert-summary'] });
            }}
          />
        </>
      )}
    </section>
  );
}

function SettingsEditor({
  subject,
  settings,
  saved,
  reload,
}: {
  subject: string;
  settings: AlertSettings;
  saved: () => void;
  reload: () => Promise<AlertSettings>;
}) {
  const component = settings.components.find((c) => c.id === subject);
  const original = component ?? settings;
  const [draft, setDraft] = useState<AlertThresholds>(() => structuredClone(original.thresholds));
  const [version, setVersion] = useState(component ? component.version : settings.version);
  const [reason, setReason] = useState('');
  const [restore, setRestore] = useState(false);
  const [simulation, setSimulation] = useState<string | null>(null);
  const [snapshot, setSnapshot] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error>();
  const [uncertainSave, setUncertainSave] = useState(false);
  const [initial] = useState(() => JSON.stringify(original.thresholds));
  const releaseDraft = useDraft(
    JSON.stringify(draft) !== initial || !!reason.trim() || restore,
    canWrite(),
  );
  const uncertain = uncertainSave || (error instanceof ApiError && error.uncertain);
  const result = useQuery({
    queryKey: ['alert-simulation', simulation],
    queryFn: ({ signal }) =>
      alertsApi<AlertSimulation>(`/configuracion/simular/${simulation}`, { signal }),
    enabled: !!simulation,
    refetchInterval: (q) =>
      q.state.error || ['completed', 'failed'].includes(q.state.data?.status ?? '') ? false : 1500,
    retry: false,
  });
  function changed(next: AlertThresholds) {
    setDraft(next);
    setSimulation(null);
    setRestore(false);
  }
  async function preview(useGeneral = false) {
    if (busy || uncertain || !canWrite()) return;
    setBusy(true);
    setError(undefined);
    try {
      const value = useGeneral ? settings.thresholds : draft;
      const response = await alertsApi<AlertSimulation>('/configuracion/simular', {
        method: 'POST',
        body: JSON.stringify({
          subject_id: subject || null,
          thresholds: value,
          expected_version: version,
          restore: useGeneral,
        }),
      });
      setRestore(useGeneral);
      setSnapshot(JSON.stringify(value));
      setSimulation(response.id);
    } catch (e) {
      setError(e instanceof Error ? e : new Error(String(e)));
    } finally {
      setBusy(false);
    }
  }
  async function save() {
    if (!simulation || busy || uncertain || !canWrite()) return;
    setBusy(true);
    setError(undefined);
    try {
      await alertsApi(subject ? `/configuracion/componentes/${subject}` : '/configuracion', {
        method: 'PUT',
        body: JSON.stringify({
          thresholds: restore ? null : draft,
          expected_version: version,
          simulation_id: simulation,
          reason,
        }),
      });
      releaseDraft();
      saved();
    } catch (e) {
      if (e instanceof ApiError && e.uncertain) setUncertainSave(true);
      setError(e instanceof Error ? e : new Error(String(e)));
    } finally {
      setBusy(false);
    }
  }
  const fields: [
    keyof Pick<
      AlertThresholds,
      'liquid_multiple' | 'repeated_life_percent' | 'installed_multiple' | 'overdue_percent'
    >,
    string,
    string,
  ][] = [
    ['liquid_multiple', 'Consumo de líquidos', 'veces el promedio'],
    ['repeated_life_percent', 'Salidas próximas', '% de vida, por debajo'],
    ['installed_multiple', 'Varias unidades instaladas', 'veces el cupo'],
    ['overdue_percent', 'Vencimientos', '% de vida recorrida'],
  ];
  return (
    <div className="sa-settings">
      <header>
        <h2>{component ? component.component : 'Umbrales generales'}</h2>
        {component && (
          <span className="sa-caption">
            {component.own ? 'Configuración propia' : 'Usa la configuración general'}
          </span>
        )}
      </header>
      <div className="sa-settings-section">
        <h3>Tipos de alerta</h3>
        <div className="sa-toggle-list">
          {Object.entries(alertKinds).map(([key, label]) => (
            <label key={key}>
              <input
                type="checkbox"
                disabled={!canWrite()}
                checked={draft.enabled[key as AlertKind]}
                onChange={(e) =>
                  changed({ ...draft, enabled: { ...draft.enabled, [key]: e.target.checked } })
                }
              />
              {label}
            </label>
          ))}
        </div>
      </div>
      <div className="sa-settings-section">
        <h3>Umbrales</h3>
        <div className="sa-thresholds">
          {fields.map(([key, label, unit]) => (
            <label key={key}>
              {label}
              <span>
                <input
                  type="number"
                  aria-label={label}
                  min={
                    key === 'overdue_percent' ? 101 : key === 'repeated_life_percent' ? 0.1 : 1.01
                  }
                  max={key === 'repeated_life_percent' ? 75 : 10000}
                  step="any"
                  disabled={!canWrite()}
                  value={draft[key]}
                  onChange={(e) => changed({ ...draft, [key]: Number(e.target.value) })}
                />
                <small>{unit}</small>
              </span>
            </label>
          ))}
        </div>
      </div>
      {canWrite() && (
        <>
          {uncertainSave && (
            <p className="notice" role="status">
              El envío está bloqueado. Revisa la configuración vigente antes de iniciar otro cambio.
            </p>
          )}
          <label>
            Motivo del cambio
            <input
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Describe el ajuste"
            />
          </label>
          <div className="sa-actions">
            <button
              className="button secondary"
              disabled={busy || uncertain}
              onClick={() => void preview()}
            >
              Previsualizar
            </button>
            {component?.own && (
              <button
                className="text-button"
                disabled={busy || uncertain}
                onClick={() => void preview(true)}
              >
                Usar general
              </button>
            )}
          </div>
          {simulation && (
            <div className="sa-preview" role="status">
              {result.error ? (
                <ErrorBox error={result.error} retry={() => void result.refetch()} />
              ) : result.data?.status === 'failed' ? (
                <p>{result.data.error}</p>
              ) : !result.data?.result ? (
                <p>Calculando previsualización…</p>
              ) : (
                <>
                  <strong>{number(result.data.result.total)} casos severos</strong>
                  <span>
                    {number(result.data.result.added ?? 0)} nuevos ·{' '}
                    {number(result.data.result.removed ?? 0)} dejan de cumplir
                  </span>
                  <div>
                    {Object.entries(result.data.result.counts).map(([key, count]) => (
                      <span key={key}>
                        {alertKinds[key as AlertKind]}: {number(count)}
                      </span>
                    ))}
                  </div>
                  {restore && <p>Se aplicará la configuración general.</p>}
                </>
              )}
            </div>
          )}
          {error != null && (
            <>
              <ErrorBox error={error} />
              <button
                className="text-button"
                onClick={async () => {
                  try {
                    const next = await reload();
                    setVersion(
                      subject
                        ? (next.components.find((c) => c.id === subject)?.version ?? null)
                        : next.version,
                    );
                    setSimulation(null);
                    setError(undefined);
                  } catch (e) {
                    setError(e instanceof Error ? e : new Error(String(e)));
                  }
                }}
              >
                Actualizar configuración y conservar borrador
              </button>
            </>
          )}
          <button
            className="button primary"
            disabled={
              busy ||
              uncertain ||
              reason.trim().length < 3 ||
              result.data?.status !== 'completed' ||
              snapshot !== JSON.stringify(restore ? settings.thresholds : draft)
            }
            onClick={() => void save()}
          >
            {busy ? 'Procesando…' : 'Guardar configuración'}
          </button>
        </>
      )}
    </div>
  );
}
