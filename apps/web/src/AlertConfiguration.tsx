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

const alertSettingsKey = ['operational-alert-settings'] as const;
type AlertComponent = AlertSettings['components'][number];

function changeAlertSubject(value: string) {
  const params = new URLSearchParams(window.location.search);
  if (value) params.set('alertSubject', value);
  else params.delete('alertSubject');
  navigate(window.location.pathname + (params.size ? `?${params}` : ''), false);
}

function useAlertSettings() {
  const client = useQueryClient();
  const [epoch, setEpoch] = useState(0);
  const query = useQuery({
    queryKey: alertSettingsKey,
    queryFn: ({ signal }) => alertsApi<AlertSettings>('/configuracion', { signal }),
  });
  async function reload() {
    const next = await query.refetch();
    if (next.error) throw next.error;
    return next.data!;
  }
  function saved() {
    void client
      .invalidateQueries({ queryKey: alertSettingsKey })
      .then(() => setEpoch((e) => e + 1));
    void client.invalidateQueries({ queryKey: ['operational-alert-summary'] });
  }
  return { query, epoch, reload, saved };
}

function SettingsScope({ subject, components }: { subject: string; components: AlertComponent[] }) {
  return (
    <div className="sa-panel sa-settings-scope">
      <label className="sa-scope">
        Aplicar a
        <select value={subject} onChange={(event) => changeAlertSubject(event.target.value)}>
          <option value="">Configuración general</option>
          {components.map((component) => (
            <option key={component.id} value={component.id}>
              {component.component} · {component.system}
            </option>
          ))}
        </select>
      </label>
      <p className="sa-caption">Los cambios requieren previsualización y motivo.</p>
    </div>
  );
}

function SettingsContent({
  subject,
  settings,
}: {
  subject: string;
  settings: ReturnType<typeof useAlertSettings>;
}) {
  const { query, epoch, saved, reload } = settings;
  if (query.error) return <ErrorBox error={query.error} retry={() => void query.refetch()} />;
  const data = query.data;
  if (!data) return <Empty title="Cargando configuración…" />;
  const component = data.components.find((item) => item.id === subject);
  if (subject && !component) {
    return (
      <Empty title="Componente no disponible">
        <button className="text-button" onClick={() => changeAlertSubject('')}>
          Abrir configuración general
        </button>
      </Empty>
    );
  }
  return (
    <>
      <SettingsScope subject={subject} components={data.components} />
      <SettingsEditor
        key={`${subject}:${epoch}`}
        subject={subject}
        component={component}
        settings={data}
        saved={saved}
        reload={reload}
      />
    </>
  );
}

function AlertSettingsHeading({ fetching, refresh }: { fetching: boolean; refresh: () => void }) {
  return (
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
        disabled={fetching}
        onClick={() => requestNavigation(refresh)}
      >
        <RefreshCw size={18} aria-hidden="true" /> Actualizar datos
      </button>
    </header>
  );
}

export function AlertConfiguration() {
  const subject = new URLSearchParams(useLocation().split('?')[1]).get('alertSubject') || '';
  const settings = useAlertSettings();
  return (
    <section className="severe-alerts sa-workspace sa-settings-workspace">
      <AlertSettingsHeading
        fetching={settings.query.isFetching}
        refresh={() => void settings.query.refetch()}
      />
      <AlertsNavigation settings />
      <SettingsContent subject={subject} settings={settings} />
    </section>
  );
}

type SettingsProps = {
  subject: string;
  component?: AlertComponent;
  settings: AlertSettings;
  saved: () => void;
  reload: () => Promise<AlertSettings>;
};
type Simulation = { id: string; snapshot: string; restore: boolean };

function settingsError(cause: unknown) {
  return cause instanceof Error ? cause : new Error(String(cause));
}

function uncertainAlertError(error: unknown) {
  return error instanceof ApiError && error.uncertain;
}

function settingsVersion(settings: AlertSettings, subject: string) {
  if (!subject) return settings.version;
  return settings.components.find((item) => item.id === subject)?.version ?? null;
}

function useSettingsPreview(simulation: Simulation | null) {
  const id = simulation?.id;
  return useQuery({
    queryKey: ['alert-simulation', id ?? null],
    queryFn: ({ signal }) => alertsApi<AlertSimulation>(`/configuracion/simular/${id}`, { signal }),
    enabled: Boolean(id),
    refetchInterval: (query) =>
      query.state.error || ['completed', 'failed'].includes(query.state.data?.status ?? '')
        ? false
        : 1500,
    retry: false,
  });
}

function beginSettingsPreview(
  subject: string,
  thresholds: AlertThresholds,
  version: number | null,
  restore: boolean,
) {
  return alertsApi<AlertSimulation>('/configuracion/simular', {
    method: 'POST',
    body: JSON.stringify({
      subject_id: subject || null,
      thresholds,
      expected_version: version,
      restore,
    }),
  });
}

function putSettings(
  subject: string,
  draft: AlertThresholds,
  version: number | null,
  simulation: Simulation,
  reason: string,
) {
  return alertsApi(subject ? `/configuracion/componentes/${subject}` : '/configuracion', {
    method: 'PUT',
    body: JSON.stringify({
      thresholds: simulation.restore ? null : draft,
      expected_version: version,
      simulation_id: simulation.id,
      reason,
    }),
  });
}

function useSettingsRequests(writable: boolean) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error>();
  const [uncertainSave, setUncertainSave] = useState(false);
  const blocked = busy || uncertainSave || uncertainAlertError(error);

  async function attempt(operation: () => Promise<void>, writes = false) {
    if (blocked || !writable) return;
    setBusy(true);
    setError(undefined);
    try {
      await operation();
    } catch (cause) {
      if (writes && uncertainAlertError(cause)) setUncertainSave(true);
      setError(settingsError(cause));
    } finally {
      setBusy(false);
    }
  }

  return { attempt, busy, blocked, error, setError, uncertainSave };
}

function useSettingsFields(original: AlertComponent | AlertSettings, writable: boolean) {
  const [draft, setDraft] = useState<AlertThresholds>(() => structuredClone(original.thresholds));
  const [version, setVersion] = useState(original.version);
  const [reason, setReason] = useState('');
  const [simulation, setSimulation] = useState<Simulation | null>(null);
  const [initial] = useState(() => JSON.stringify(original.thresholds));
  const releaseDraft = useDraft(
    JSON.stringify(draft) !== initial || !!reason.trim() || Boolean(simulation?.restore),
    writable,
  );
  function update(next: AlertThresholds) {
    setDraft(next);
    setSimulation(null);
  }
  return {
    draft,
    update,
    version,
    setVersion,
    reason,
    setReason,
    simulation,
    setSimulation,
    releaseDraft,
  };
}

function useThresholdDraft({ subject, component, settings, saved, reload }: SettingsProps) {
  const writable = canWrite();
  const fields = useSettingsFields(component ?? settings, writable);
  const { draft, version, reason, simulation, setSimulation, setVersion, releaseDraft } = fields;
  const requests = useSettingsRequests(writable);
  const result = useSettingsPreview(simulation);

  function preview(restore = false) {
    const value = restore ? settings.thresholds : draft;
    return requests.attempt(async () => {
      const response = await beginSettingsPreview(subject, value, version, restore);
      setSimulation({ id: response.id, snapshot: JSON.stringify(value), restore });
    });
  }

  function save() {
    if (!simulation?.id) return;
    return requests.attempt(async () => {
      await putSettings(subject, draft, version, simulation, reason);
      releaseDraft();
      saved();
    }, true);
  }

  async function recover() {
    try {
      const next = await reload();
      setVersion(settingsVersion(next, subject));
      setSimulation(null);
      requests.setError(undefined);
    } catch (cause) {
      requests.setError(settingsError(cause));
    }
  }

  return { ...fields, ...requests, result, preview, save, recover, writable };
}

type SettingsDraft = ReturnType<typeof useThresholdDraft>;

function SettingsEditorHeading({ component }: { component?: AlertComponent }) {
  return (
    <header>
      <h2>{component?.component ?? 'Umbrales generales'}</h2>
      {component && (
        <span className="sa-caption">
          {component.own ? 'Configuración propia' : 'Usa la configuración general'}
        </span>
      )}
    </header>
  );
}

function AlertKindOptions({ model }: { model: SettingsDraft }) {
  const { draft, update, writable } = model;
  return (
    <div className="sa-settings-section">
      <h3>Tipos de alerta</h3>
      <div className="sa-toggle-list">
        {Object.entries(alertKinds).map(([key, label]) => (
          <label key={key}>
            <input
              type="checkbox"
              disabled={!writable}
              checked={draft.enabled[key as AlertKind]}
              onChange={(event) =>
                update({ ...draft, enabled: { ...draft.enabled, [key]: event.target.checked } })
              }
            />
            {label}
          </label>
        ))}
      </div>
    </div>
  );
}

const fields = [
  {
    key: 'liquid_multiple',
    label: 'Consumo de líquidos',
    unit: 'veces el promedio',
    min: 1.01,
    max: 10000,
  },
  {
    key: 'repeated_life_percent',
    label: 'Salidas próximas',
    unit: '% de vida, por debajo',
    min: 0.1,
    max: 75,
  },
  {
    key: 'installed_multiple',
    label: 'Varias unidades instaladas',
    unit: 'veces el cupo',
    min: 1.01,
    max: 10000,
  },
  {
    key: 'overdue_percent',
    label: 'Vencimientos',
    unit: '% de vida recorrida',
    min: 101,
    max: 10000,
  },
] as const;

function ThresholdFields({ model }: { model: SettingsDraft }) {
  const { draft, update, writable } = model;
  return (
    <div className="sa-settings-section">
      <h3>Umbrales</h3>
      <div className="sa-thresholds">
        {fields.map(({ key, label, unit, min, max }) => (
          <label key={key}>
            {label}
            <span>
              <input
                type="number"
                aria-label={label}
                min={min}
                max={max}
                step="any"
                disabled={!writable}
                value={draft[key]}
                onChange={(event) => update({ ...draft, [key]: Number(event.target.value) })}
              />
              <small>{unit}</small>
            </span>
          </label>
        ))}
      </div>
    </div>
  );
}

function SettingsPreviewValue({
  query,
  restore,
}: {
  query: SettingsDraft['result'];
  restore: boolean;
}) {
  if (query.error) return <ErrorBox error={query.error} retry={() => void query.refetch()} />;
  const data = query.data;
  if (data?.status === 'failed') return <p>{data.error}</p>;
  const result = data?.result;
  if (!result) return <p>Calculando previsualización…</p>;
  return (
    <>
      <strong>{number(result.total)} casos severos</strong>
      <span>
        {number(result.added ?? 0)} nuevos · {number(result.removed ?? 0)} dejan de cumplir
      </span>
      <div>
        {Object.entries(result.counts).map(([key, count]) => (
          <span key={key}>
            {alertKinds[key as AlertKind]}: {number(count)}
          </span>
        ))}
      </div>
      {restore && <p>Se aplicará la configuración general.</p>}
    </>
  );
}

function SettingsPreviewStatus({
  simulation,
  result,
}: Pick<SettingsDraft, 'simulation' | 'result'>) {
  if (!simulation?.id) return null;
  return (
    <div className="sa-preview" role="status">
      <SettingsPreviewValue query={result} restore={simulation.restore} />
    </div>
  );
}

function completedCurrentPreview(model: SettingsDraft, general: AlertThresholds) {
  if (model.result.data?.status !== 'completed') return false;
  const current = model.simulation?.restore ? general : model.draft;
  return model.simulation?.snapshot === JSON.stringify(current);
}

function SettingsPreviewCommands({ own, model }: { own?: boolean; model: SettingsDraft }) {
  const { blocked, preview, reason, setReason } = model;
  return (
    <>
      <label>
        Motivo del cambio
        <input
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          placeholder="Describe el ajuste"
        />
      </label>
      <div className="sa-actions">
        <button className="button secondary" disabled={blocked} onClick={() => void preview()}>
          Previsualizar
        </button>
        {own && (
          <button className="text-button" disabled={blocked} onClick={() => void preview(true)}>
            Usar general
          </button>
        )}
      </div>
    </>
  );
}

function SettingsSaveRecovery({ model }: { model: SettingsDraft }) {
  if (!model.error) return null;
  return (
    <>
      <ErrorBox error={model.error} />
      <button className="text-button" onClick={() => void model.recover()}>
        Actualizar configuración y conservar borrador
      </button>
    </>
  );
}

function SettingsActions({
  model,
  general,
  own,
}: {
  model: SettingsDraft;
  general: AlertThresholds;
  own?: boolean;
}) {
  const { simulation, result, busy, blocked, reason, uncertainSave, save } = model;
  return (
    <>
      {uncertainSave && (
        <p className="notice" role="status">
          El envío está bloqueado. Revisa la configuración vigente antes de iniciar otro cambio.
        </p>
      )}
      <SettingsPreviewCommands own={own} model={model} />
      <SettingsPreviewStatus simulation={simulation} result={result} />
      <SettingsSaveRecovery model={model} />
      <button
        className="button primary"
        disabled={blocked || reason.trim().length < 3 || !completedCurrentPreview(model, general)}
        onClick={() => void save()}
      >
        {busy ? 'Procesando…' : 'Guardar configuración'}
      </button>
    </>
  );
}

function SettingsEditor(props: SettingsProps) {
  const model = useThresholdDraft(props);
  return (
    <div className="sa-settings">
      <SettingsEditorHeading component={props.component} />
      <AlertKindOptions model={model} />
      <ThresholdFields model={model} />
      {model.writable && (
        <SettingsActions
          model={model}
          general={props.settings.thresholds}
          own={props.component?.own}
        />
      )}
    </div>
  );
}
