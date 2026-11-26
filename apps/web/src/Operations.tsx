import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import {
  api,
  ApiError,
  alertLabels,
  mpLabels,
  type Alert,
  type AlertStatus,
  type Maintenance,
  type MaintenancePlan,
  type MPStatus,
} from './api';
import { MaintenanceExecutionChecklist } from './MaintenanceExecutionChecklist';
import {
  emptyExecution,
  executionObservations,
  executionScope,
  recordExecutionObservation,
  submittedExecution,
  type ExecutionObservations,
} from './MaintenanceExecutionState';
import { matchedMaintenancePlan, useMaintenanceOperationPlan } from './MaintenanceOperationPlan';
import { ErrorBox, Modal } from './ui';
import { useDraft } from './NavigationGuard';
import { requestNavigation } from './navigationBlocker';

type RegistrationStatus = 'draft' | 'confirmed';

function optionalFormText(form: FormData, name: string) {
  const value = form.get(name);
  return typeof value === 'string' && value ? value : null;
}

function MaintenanceTypeField({
  options,
  value,
  isFetching,
  pending,
  onChange,
}: {
  options?: string[];
  value: string;
  isFetching: boolean;
  pending: boolean;
  onChange: (value: string) => void;
}) {
  if (!options?.length)
    return (
      <input
        name="maintenance_type"
        aria-label="Tipo de MP"
        required
        maxLength={50}
        placeholder={pending ? 'Selecciona un padrón' : 'Sin MP definido en el plan'}
        value={value}
        disabled
        readOnly
      />
    );
  return (
    <select
      name="maintenance_type"
      aria-label="Tipo de MP"
      required
      value={value}
      disabled={isFetching}
      onChange={(event) => onChange(event.target.value)}
    >
      {options.map((mp) => (
        <option key={mp} value={mp}>
          {mp}
        </option>
      ))}
    </select>
  );
}

function RegistrationDetails({
  status,
  setStatus,
}: {
  status: RegistrationStatus;
  setStatus: (status: RegistrationStatus) => void;
}) {
  return (
    <>
      <label>
        Fecha del mantenimiento
        <input name="performed_on" type="date" required defaultValue={localYesterday()} />
      </label>
      <label className="span-2">
        Orden de trabajo
        <input name="work_order" required maxLength={100} placeholder="Número de OT" />
      </label>
      <label className="span-2">
        Observación <span className="optional">opcional</span>
        <textarea
          name="notes"
          maxLength={2000}
          rows={3}
          placeholder="Información que ayude a entender este registro"
        />
      </label>
      <label className="span-2">
        Guardar como
        <select
          value={status}
          onChange={(event) => setStatus(event.target.value as RegistrationStatus)}
        >
          <option value="draft">Borrador — revisar antes de confirmar</option>
          <option value="confirmed">Confirmado — incluir en el cálculo</option>
        </select>
      </label>
    </>
  );
}

function MaintenanceActions({
  close,
  pending,
  disabled,
  label,
  danger = false,
}: {
  close: () => void;
  pending: boolean;
  disabled: boolean;
  label: string;
  danger?: boolean;
}) {
  return (
    <div className="form-actions">
      <button type="button" className="button secondary" onClick={close} disabled={pending}>
        Cancelar
      </button>
      <button className={danger ? 'button danger' : 'button primary'} disabled={disabled}>
        {pending ? 'Guardando…' : label}
      </button>
    </div>
  );
}

function RegistrationFeedback({
  status,
  error,
  uncertain,
}: {
  status: RegistrationStatus;
  error: Error | null;
  uncertain: boolean;
}) {
  return (
    <>
      {status === 'confirmed' && (
        <div className="notice">
          Al guardar, este MP participará en el próximo cálculo. Si necesitas corregirlo después,
          podrás anularlo y registrar uno nuevo.
        </div>
      )}
      {error && <ErrorBox error={error} />}
      {uncertain && (
        <p className="muted">
          Revisa el historial antes de enviar otro registro. No reintentamos escrituras
          automáticamente.
        </p>
      )}
    </>
  );
}

function useMaintenanceRegistration(padron: string) {
  const [padronValue, setPadronValue] = useState(padron);
  const [requestedMp, setRequestedMp] = useState('');
  const [execution, setExecution] = useState(emptyExecution);
  const key = padronValue.trim();
  const plan = useMaintenanceOperationPlan(key, requestedMp);
  const data = matchedMaintenancePlan(plan.data, key, requestedMp);
  const ready = plan.isFetching ? undefined : data;
  const scope = ready ? executionScope(ready) : '';
  const maintenanceType = requestedMp || data?.maintenance_type || '';

  function changePadron(value: string) {
    setPadronValue(value);
    setRequestedMp('');
    completeAll();
  }
  function changeMp(value: string) {
    if (value === maintenanceType) return;
    setRequestedMp(value);
    completeAll();
  }
  function completeAll() {
    setExecution(emptyExecution);
  }
  function observe(row: number, observation: string | null) {
    setExecution((current) => recordExecutionObservation(current, scope, row, observation));
  }

  return {
    padronValue,
    plan,
    ready,
    maintenanceType,
    observations: executionObservations(execution, scope),
    changePadron,
    changeMp,
    completeAll,
    observe,
  };
}

function useMaintenanceSubmission({
  ready,
  observations,
  status,
  onClose,
  onSaved,
}: {
  ready: MaintenancePlan | undefined;
  observations: ExecutionObservations;
  status: RegistrationStatus;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const client = useQueryClient();
  const [dirty, setDirty] = useState(false);
  const releaseDraft = useDraft(dirty);
  const mutation = useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      api('/mantenimientos', { method: 'POST', body: JSON.stringify(body) }),
    onSuccess: async () => {
      releaseDraft();
      await client.invalidateQueries();
      onSaved(status === 'confirmed' ? 'MP confirmado.' : 'MP guardado como borrador.');
      onClose();
    },
    onError: () => {
      void client.invalidateQueries();
    },
  });
  const uncertain = mutation.error instanceof ApiError && mutation.error.uncertain;
  const locked = mutation.isPending || uncertain;
  function close() {
    if (mutation.isPending) return;
    requestNavigation(() => {
      releaseDraft();
      onClose();
    });
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!ready || locked) return;
    const values = new FormData(event.currentTarget);
    mutation.mutate({
      padron: values.get('padron'),
      maintenance_type: values.get('maintenance_type'),
      performed_on: values.get('performed_on'),
      work_order: values.get('work_order'),
      notes: optionalFormText(values, 'notes'),
      status,
      execution_items: submittedExecution(ready.items, observations),
    });
  }
  return {
    close,
    submit,
    error: mutation.error,
    uncertain,
    locked,
    pending: mutation.isPending,
    markDirty: () => setDirty(true),
  };
}

export function MaintenanceForm({
  padron = '',
  onClose,
  onSaved,
}: {
  padron?: string;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const [status, setStatus] = useState<RegistrationStatus>('confirmed');
  const registration = useMaintenanceRegistration(padron);
  const { plan, ready, observations, padronValue, maintenanceType } = registration;
  const submission = useMaintenanceSubmission({ ready, observations, status, onClose, onSaved });
  return (
    <Modal
      open
      title="Registrar mantenimiento"
      description="Guarda un MP en Allin. Los archivos Excel no se modifican."
      onClose={submission.close}
      busy={submission.pending}
      closeOnOutside
      wide
    >
      <form onSubmit={submission.submit} onChangeCapture={submission.markDirty} className="form">
        <fieldset disabled={submission.locked} className="form-grid">
          <label>
            Padrón
            <input
              name="padron"
              value={padronValue}
              required
              maxLength={50}
              readOnly={Boolean(padron)}
              placeholder="Ej. 2001"
              onChange={(event) => registration.changePadron(event.target.value)}
            />
          </label>
          <label>
            Tipo de MP
            <MaintenanceTypeField
              options={plan.data?.available_mps}
              value={maintenanceType}
              isFetching={plan.isFetching}
              pending={plan.isPending}
              onChange={registration.changeMp}
            />
          </label>
          <RegistrationDetails status={status} setStatus={setStatus} />
        </fieldset>
        {plan.error && <ErrorBox error={plan.error} />}
        {plan.isFetching && <p className="muted">Cargando plan de la familia…</p>}
        {ready && (
          <MaintenanceExecutionChecklist
            plan={ready}
            disabled={submission.locked}
            observations={observations}
            onObservation={registration.observe}
            onCompleteAll={registration.completeAll}
          />
        )}
        <RegistrationFeedback
          status={status}
          error={submission.error}
          uncertain={submission.uncertain}
        />
        <MaintenanceActions
          close={submission.close}
          pending={submission.pending}
          disabled={submission.locked || !ready}
          label={status === 'confirmed' ? 'Guardar y confirmar MP' : 'Guardar borrador'}
        />
      </form>
    </Modal>
  );
}

function localYesterday() {
  const value = new Date();
  value.setDate(value.getDate() - 1);
  const month = String(value.getMonth() + 1).padStart(2, '0');
  const day = String(value.getDate()).padStart(2, '0');
  return `${value.getFullYear()}-${month}-${day}`;
}

export function MaintenanceTransition({
  item,
  target,
  onClose,
  onSaved,
}: {
  item: Maintenance;
  target: MPStatus;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const client = useQueryClient();
  const [dirty, setDirty] = useState(false);
  const releaseDraft = useDraft(dirty);
  const presentation =
    target === 'confirmed'
      ? { verb: 'Confirmar', description: 'Este MP se incluirá en el cálculo preventivo.' }
      : {
          verb: 'Anular',
          description: 'Este MP dejará de participar en el cálculo. No se borrará del historial.',
        };
  const voiding = target === 'voided';
  const close = () => {
    if (mutation.isPending) return;
    requestNavigation(() => {
      releaseDraft();
      onClose();
    });
  };
  const mutation = useMutation({
    mutationFn: (reason: string | null) =>
      api(`/mantenimientos/${item.id}/estado`, {
        method: 'PATCH',
        body: JSON.stringify({
          status: target,
          expected_version: item.version,
          reason,
        }),
      }),
    onSuccess: async () => {
      releaseDraft();
      await client.invalidateQueries();
      onSaved(`MP ${mpLabels[target].toLowerCase()}. El cambio quedó registrado.`);
      onClose();
    },
    onError: () => {
      void client.invalidateQueries();
    },
  });
  const blocked = mutation.isPending || mutation.isError;
  return (
    <Modal
      open
      title={`${presentation.verb} ${item.maintenance_type}`}
      description={`OT ${item.work_order || 'sin número'}. El historial y la auditoría se conservarán.`}
      onClose={close}
      busy={mutation.isPending}
      closeOnOutside
    >
      <form
        className="form"
        onChangeCapture={() => setDirty(true)}
        onSubmit={(e) => {
          e.preventDefault();
          if (!blocked) mutation.mutate(optionalFormText(new FormData(e.currentTarget), 'reason'));
        }}
      >
        <p>{presentation.description}</p>
        <label>
          Motivo u observación <span className="optional">opcional</span>
          <textarea name="reason" maxLength={2000} rows={3} />
        </label>
        {mutation.error && <ErrorBox error={mutation.error} />}
        <MaintenanceActions
          close={close}
          pending={mutation.isPending}
          disabled={blocked}
          label={voiding ? 'Anular MP' : 'Confirmar MP'}
          danger={voiding}
        />
      </form>
    </Modal>
  );
}

export function AlertActionForm({
  alert,
  onClose,
  onSaved,
}: {
  alert: Alert;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const client = useQueryClient();
  const [status, setStatus] = useState<AlertStatus>(alert.current_status);
  const mutation = useMutation({
    mutationFn: (values: FormData) =>
      api(`/alertas/${alert.id}/acciones`, {
        method: 'POST',
        body: JSON.stringify({
          status,
          comment: values.get('comment') || null,
          dismissal_reason: status === 'dismissed' ? values.get('dismissal_reason') : null,
        }),
      }),
    onSuccess: async () => {
      await client.invalidateQueries();
      onSaved('Seguimiento de la alerta guardado.');
      onClose();
    },
    onError: () => {
      void client.invalidateQueries();
    },
  });
  const blocked =
    mutation.isPending || (mutation.error instanceof ApiError && mutation.error.uncertain);
  return (
    <Modal
      open
      title="Seguimiento de alerta"
      description={`Padrón ${alert.padron} · ${alert.title}`}
      onClose={onClose}
      busy={mutation.isPending}
    >
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          if (!blocked) mutation.mutate(new FormData(e.currentTarget));
        }}
      >
        <p>{alert.detail}</p>
        <label>
          Estado de atención
          <select value={status} onChange={(e) => setStatus(e.target.value as AlertStatus)}>
            {Object.entries(alertLabels).map(([value, label]) => (
              <option value={value} key={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Comentario <span className="optional">opcional</span>
          <textarea name="comment" rows={3} maxLength={2000} />
        </label>
        {status === 'dismissed' && (
          <label>
            Motivo del descarte
            <textarea name="dismissal_reason" required rows={2} maxLength={2000} />
          </label>
        )}
        <p className="muted">
          La atención no cambia el cálculo ni elimina la evidencia de la alerta.
        </p>
        {mutation.error && <ErrorBox error={mutation.error} />}
        <div className="form-actions">
          <button
            type="button"
            className="button secondary"
            onClick={onClose}
            disabled={mutation.isPending}
          >
            Cancelar
          </button>
          <button className="button primary" disabled={blocked}>
            {mutation.isPending ? 'Guardando…' : 'Guardar seguimiento'}
          </button>
        </div>
      </form>
    </Modal>
  );
}
