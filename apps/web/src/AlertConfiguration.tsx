import { useState } from 'react';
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
import { number } from './api';

export function AlertConfiguration() {
  const client = useQueryClient();
  const settings = useQuery({
    queryKey: ['operational-alert-settings'],
    queryFn: ({ signal }) => alertsApi<AlertSettings>('/configuracion', { signal }),
  });
  const [subject, setSubject] = useState('');
  const [epoch, setEpoch] = useState(0);
  if (settings.error)
    return <ErrorBox error={settings.error} retry={() => void settings.refetch()} />;
  if (!settings.data) return <Empty title="Cargando configuración…" />;
  return (
    <section className="severe-alerts">
      <label className="sa-scope">
        Aplicar a
        <select value={subject} onChange={(e) => setSubject(e.target.value)}>
          <option value="">Configuración general</option>
          {settings.data.components.map((c) => (
            <option key={c.id} value={c.id}>
              {c.component} · {c.system}
            </option>
          ))}
        </select>
      </label>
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
    if (!simulation) return;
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
      saved();
    } catch (e) {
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
      <div className="sa-thresholds">
        {fields.map(([key, label, unit]) => (
          <label key={key}>
            {label}
            <span>
              <input
                type="number"
                aria-label={label}
                min={key === 'overdue_percent' ? 101 : key === 'repeated_life_percent' ? 0.1 : 1.01}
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
      {canWrite() && (
        <>
          <label>
            Motivo del cambio
            <input
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Describe el ajuste"
            />
          </label>
          <div className="sa-actions">
            <button className="button secondary" disabled={busy} onClick={() => void preview()}>
              Previsualizar
            </button>
            {component?.own && (
              <button className="text-button" disabled={busy} onClick={() => void preview(true)}>
                Usar general
              </button>
            )}
          </div>
          {simulation && (
            <div className="sa-preview" role="status">
              {result.error ? (
                <ErrorBox error={result.error} />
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
