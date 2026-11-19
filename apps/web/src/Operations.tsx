import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, ClipboardList, Package, Wrench } from 'lucide-react';
import {
  useEffect,
  useRef,
  useState,
  type Dispatch,
  type FormEvent,
  type SetStateAction,
} from 'react';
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
import { ErrorBox, Modal } from './ui';
import { useDraft } from './NavigationGuard';
import { requestNavigation } from './navigationBlocker';

export function MaintenanceForm({
  padron = '',
  onClose,
  onSaved,
}: {
  padron?: string;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const client = useQueryClient();
  const [dirty, setDirty] = useState(false);
  const releaseDraft = useDraft(dirty);
  const close = () => {
    if (mutation.isPending) return;
    requestNavigation(() => {
      releaseDraft();
      onClose();
    });
  };
  const [padronValue, setPadronValue] = useState(padron);
  const [maintenanceType, setMaintenanceType] = useState('');
  const [execution, setExecution] = useState<
    Record<number, { completed: boolean; observation: string }>
  >({});
  const initializedPlan = useRef('');
  const [status, setStatus] = useState<'draft' | 'confirmed'>('confirmed');
  const plan = useQuery({
    queryKey: ['maintenance-plan', padronValue.trim(), maintenanceType],
    queryFn: ({ signal }) => {
      const params = maintenanceType
        ? `?maintenance_type=${encodeURIComponent(maintenanceType)}`
        : '';
      return api<MaintenancePlan>(
        `/padrones/${encodeURIComponent(padronValue.trim())}/plan-mantenimiento${params}`,
        { signal },
      );
    },
    enabled: Boolean(padronValue.trim()),
    retry: false,
    staleTime: 60_000,
  });
  useEffect(() => {
    if (!plan.data || plan.data.padron !== padronValue.trim()) return;
    if (!maintenanceType && plan.data.maintenance_type) {
      setMaintenanceType(plan.data.maintenance_type);
    }
    const requestedMp = maintenanceType || plan.data.maintenance_type;
    if (plan.data.maintenance_type !== requestedMp) return;
    const key = `${plan.data.batch_id}:${plan.data.family}:${plan.data.maintenance_type}`;
    if (initializedPlan.current !== key) {
      setExecution(
        Object.fromEntries(
          plan.data.items.map((item) => [item.source_row, { completed: true, observation: '' }]),
        ),
      );
      initializedPlan.current = key;
    }
  }, [maintenanceType, padronValue, plan.data]);
  const planReady = Boolean(
    plan.data &&
    plan.data.padron === padronValue.trim() &&
    maintenanceType &&
    plan.data.maintenance_type === maintenanceType &&
    !plan.isFetching,
  );
  const incomplete = Object.values(execution).filter((item) => !item.completed).length;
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
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    mutation.mutate({
      padron: values.get('padron'),
      maintenance_type: values.get('maintenance_type'),
      performed_on: values.get('performed_on'),
      work_order: values.get('work_order'),
      notes: values.get('notes') || null,
      status,
      execution_items: (plan.data?.items ?? []).map((item) => ({
        source_row: item.source_row,
        completed: execution[item.source_row]?.completed ?? true,
        observation: execution[item.source_row]?.completed
          ? null
          : execution[item.source_row]?.observation || null,
      })),
    });
  }
  return (
    <Modal
      open
      title="Registrar mantenimiento"
      description="Guarda un MP en Allin. Los archivos Excel no se modifican."
      onClose={close}
      busy={mutation.isPending}
      closeOnOutside
      wide
    >
      <form onSubmit={submit} onChangeCapture={() => setDirty(true)} className="form">
        <fieldset disabled={mutation.isPending || uncertain} className="form-grid">
          <label>
            Padrón
            <input
              name="padron"
              value={padronValue}
              required
              maxLength={50}
              readOnly={Boolean(padron)}
              placeholder="Ej. 2001"
              onChange={(event) => {
                setPadronValue(event.target.value);
                setMaintenanceType('');
                setExecution({});
                initializedPlan.current = '';
              }}
            />
          </label>
          <label>
            Tipo de MP
            {plan.data?.available_mps.length ? (
              <select
                name="maintenance_type"
                aria-label="Tipo de MP"
                required
                value={maintenanceType}
                disabled={plan.isFetching}
                onChange={(event) => setMaintenanceType(event.target.value)}
              >
                {plan.data.available_mps.map((mp) => (
                  <option key={mp} value={mp}>
                    {mp}
                  </option>
                ))}
              </select>
            ) : (
              <input
                name="maintenance_type"
                aria-label="Tipo de MP"
                required
                maxLength={50}
                placeholder={plan.isPending ? 'Selecciona un padrón' : 'Sin MP definido en el plan'}
                value={maintenanceType}
                disabled
                readOnly
              />
            )}
          </label>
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
              onChange={(e) => setStatus(e.target.value as 'draft' | 'confirmed')}
            >
              <option value="draft">Borrador — revisar antes de confirmar</option>
              <option value="confirmed">Confirmado — incluir en el cálculo</option>
            </select>
          </label>
        </fieldset>
        {plan.error && <ErrorBox error={plan.error} />}
        {plan.isFetching && padronValue && <p className="muted">Cargando plan de la familia…</p>}
        {plan.data && planReady && (
          <fieldset disabled={mutation.isPending || uncertain} className="execution-checklist">
            <div className="execution-heading">
              <div>
                <ClipboardList size={20} />
                <div>
                  <h3>Ejecución del {maintenanceType}</h3>
                  <p>
                    Familia {plan.data.family || 'sin familia'} · {plan.data.items.length} elementos
                  </p>
                </div>
              </div>
              {incomplete > 0 && (
                <button
                  type="button"
                  className="text-button"
                  onClick={() =>
                    setExecution(
                      Object.fromEntries(
                        plan.data.items.map((item) => [
                          item.source_row,
                          { completed: true, observation: '' },
                        ]),
                      ),
                    )
                  }
                >
                  Marcar todo realizado
                </button>
              )}
            </div>
            {plan.data.items.length === 0 ? (
              <div className="execution-empty">{plan.data.message}</div>
            ) : (
              <div className="execution-list execution-sections">
                {plan.data.independent_tasks.length > 0 && (
                  <section className="execution-section" aria-labelledby="independent-work-title">
                    <h4 id="independent-work-title">
                      <Wrench size={16} /> Trabajos independientes
                      <span>{plan.data.independent_tasks.length}</span>
                    </h4>
                    {plan.data.independent_tasks.map((item) =>
                      executionRow(item, false, execution, setExecution),
                    )}
                  </section>
                )}
                {plan.data.part_groups.length > 0 && (
                  <section className="execution-section" aria-labelledby="parts-title">
                    <h4 id="parts-title">
                      <Package size={16} /> Repuestos
                      <span>
                        {plan.data.part_groups.reduce(
                          (total, group) => total + group.items.length,
                          0,
                        )}
                      </span>
                    </h4>
                    {plan.data.part_groups.map((group) => (
                      <div
                        className="execution-activity"
                        key={`${group.activity}:${group.items.map((item) => item.source_row).join('-')}`}
                      >
                        <div className="execution-activity-title">
                          <span>Actividad</span>
                          <strong>{group.activity}</strong>
                        </div>
                        {group.items.map((item) =>
                          executionRow(item, true, execution, setExecution),
                        )}
                      </div>
                    ))}
                  </section>
                )}
              </div>
            )}
            <div className="execution-summary" role="status">
              {incomplete === 0
                ? 'Todos aparecen realizados. Desmarca únicamente lo que no se hizo.'
                : `${incomplete} ${incomplete === 1 ? 'elemento no realizado' : 'elementos no realizados'}`}
            </div>
          </fieldset>
        )}
        {status === 'confirmed' && (
          <div className="notice">
            Al guardar, este MP participará en el próximo cálculo. Si necesitas corregirlo después,
            podrás anularlo y registrar uno nuevo.
          </div>
        )}
        {mutation.error && <ErrorBox error={mutation.error} />}
        {uncertain && (
          <p className="muted">
            Revisa el historial antes de enviar otro registro. No reintentamos escrituras
            automáticamente.
          </p>
        )}
        <div className="form-actions">
          <button
            type="button"
            className="button secondary"
            onClick={close}
            disabled={mutation.isPending}
          >
            Cancelar
          </button>
          <button
            className="button primary"
            disabled={mutation.isPending || uncertain || !planReady}
          >
            {mutation.isPending
              ? 'Guardando…'
              : status === 'confirmed'
                ? 'Guardar y confirmar MP'
                : 'Guardar borrador'}
          </button>
        </div>
      </form>
    </Modal>
  );
}

function executionRow(
  item: MaintenancePlan['items'][number],
  isPart: boolean,
  execution: Record<number, { completed: boolean; observation: string }>,
  setExecution: Dispatch<
    SetStateAction<Record<number, { completed: boolean; observation: string }>>
  >,
) {
  const state = execution[item.source_row] ?? { completed: true, observation: '' };
  const controlledPart = item.component || '';
  const title = item.activity || 'Trabajo del plan';
  const references = [item.code, controlledPart].filter(Boolean);
  const meta = [
    references.length
      ? references.join(' · ')
      : isPart
        ? 'Código o componente controlado pendiente'
        : '',
    isPart && item.quantity != null ? `${item.quantity} ${item.unit || ''}`.trim() : '',
  ]
    .filter(Boolean)
    .join(' · ');
  return (
    <div
      className={`execution-row ${state.completed ? '' : 'not-completed'}`}
      key={item.source_row}
    >
      <div className="execution-item">
        <span className="execution-icon">
          {isPart ? <Package size={17} /> : <Wrench size={17} />}
        </span>
        <div>
          {!isPart && <strong>{title}</strong>}
          {meta && <small>{meta}</small>}
        </div>
      </div>
      <label className="execution-toggle">
        <input
          type="checkbox"
          aria-label="Realizado"
          checked={state.completed}
          onChange={(event) =>
            setExecution((current) => ({
              ...current,
              [item.source_row]: {
                completed: event.target.checked,
                observation: event.target.checked ? '' : state.observation,
              },
            }))
          }
        />
        <span>
          <Check size={15} /> Realizado
        </span>
      </label>
      {!state.completed && (
        <label className="execution-observation">
          ¿Por qué no se realizó?
          <textarea
            required
            autoFocus
            rows={2}
            maxLength={2000}
            value={state.observation}
            placeholder="Ej. No llegó el repuesto"
            onChange={(event) =>
              setExecution((current) => ({
                ...current,
                [item.source_row]: {
                  completed: false,
                  observation: event.target.value,
                },
              }))
            }
          />
        </label>
      )}
    </div>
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
  const close = () => {
    if (mutation.isPending) return;
    requestNavigation(() => {
      releaseDraft();
      onClose();
    });
  };
  const mutation = useMutation({
    mutationFn: (reason: string) =>
      api(`/mantenimientos/${item.id}/estado`, {
        method: 'PATCH',
        body: JSON.stringify({
          status: target,
          expected_version: item.version,
          reason: reason || null,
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
  return (
    <Modal
      open
      title={`${target === 'confirmed' ? 'Confirmar' : 'Anular'} ${item.maintenance_type}`}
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
          mutation.mutate(String(new FormData(e.currentTarget).get('reason') || ''));
        }}
      >
        <p>
          {target === 'confirmed'
            ? 'Este MP se incluirá en el cálculo preventivo.'
            : 'Este MP dejará de participar en el cálculo. No se borrará del historial.'}
        </p>
        <label>
          Motivo u observación <span className="optional">opcional</span>
          <textarea name="reason" maxLength={2000} rows={3} />
        </label>
        {mutation.error && <ErrorBox error={mutation.error} />}
        <div className="form-actions">
          <button
            type="button"
            className="button secondary"
            onClick={close}
            disabled={mutation.isPending}
          >
            Cancelar
          </button>
          <button
            className={`button ${target === 'voided' ? 'danger' : 'primary'}`}
            disabled={mutation.isPending || mutation.isError}
          >
            {mutation.isPending ? 'Guardando…' : target === 'voided' ? 'Anular MP' : 'Confirmar MP'}
          </button>
        </div>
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
          mutation.mutate(new FormData(e.currentTarget));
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
          <button
            className="button primary"
            disabled={
              mutation.isPending || (mutation.error instanceof ApiError && mutation.error.uncertain)
            }
          >
            {mutation.isPending ? 'Guardando…' : 'Guardar seguimiento'}
          </button>
        </div>
      </form>
    </Modal>
  );
}
