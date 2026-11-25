import { Plus, RotateCcw, X } from 'lucide-react';
import { number, type FamilyPlanPanel, type FamilyPlanSequenceStep } from './api';
import { kilometers } from './distanceFormat';
import { maxIntervalKm, usePlanSubstitutes, useSequenceInterval } from './MaintenancePlanEdits';
import type { Part } from './MaintenancePlanQuery';
import { requestNavigation } from './navigationBlocker';
import { ErrorBox, Modal } from './ui';

type CycleActions = {
  activeMp: string;
  setMp: (value: string) => void;
  editInterval: (step: FamilyPlanSequenceStep) => void;
};

function PlanCycleStep({
  step,
  activeMp,
  setMp,
  editInterval,
}: CycleActions & { step: FamilyPlanSequenceStep }) {
  const overridden = Boolean(step.override_version);
  return (
    <div className="family-plan-sequence-step">
      <button
        className={`family-plan-node ${activeMp === step.current_maintenance ? 'selected' : ''}`}
        onClick={() => setMp(step.current_maintenance)}
      >
        {step.current_maintenance}
      </button>
      <span className="family-plan-transition">
        <button
          className={`family-plan-interval-button ${overridden ? 'overridden' : ''}`}
          type="button"
          aria-label={`Editar recorrido de ${step.current_maintenance} a ${step.next_maintenance}`}
          onClick={() => editInterval(step)}
        >
          <strong>{kilometers(step.interval_km)} km</strong>
          <small>{overridden ? 'Modificado' : 'Editar'}</small>
        </button>
        <i aria-hidden="true">→</i>
      </span>
    </div>
  );
}

function PlanCycleContents({
  steps,
  ...actions
}: CycleActions & { steps: FamilyPlanSequenceStep[] }) {
  const last = steps.at(-1);
  if (!last)
    return (
      <p className="family-plan-missing">Esta familia no tiene una secuencia ordinaria válida.</p>
    );
  return (
    <>
      <div className="family-plan-sequence" aria-label="Secuencia ordinaria de mantenimientos">
        {steps.map((step) => (
          <PlanCycleStep
            key={`${step.current_maintenance}-${step.next_maintenance}`}
            step={step}
            {...actions}
          />
        ))}
        <button
          className="family-plan-node family-plan-cycle-return"
          aria-label={`El ciclo vuelve a ${last.next_maintenance}`}
          onClick={() => actions.setMp(last.next_maintenance)}
        >
          {last.next_maintenance}
        </button>
      </div>
      <p className="family-plan-cycle-help">
        El ciclo vuelve a {last.next_maintenance} y continúa siguiendo el kilometraje indicado entre
        mantenimientos.
      </p>
    </>
  );
}

export function PlanCycle({ data, ...actions }: CycleActions & { data: FamilyPlanPanel }) {
  return (
    <section className="family-plan-flow" aria-labelledby="family-plan-flow-title">
      <div className="family-plan-block-heading">
        <h3 id="family-plan-flow-title">Cómo avanza el plan</h3>
      </div>
      <PlanCycleContents steps={data.sequence_steps} {...actions} />
    </section>
  );
}

function sentenceCase(value: string) {
  const text = value.trim();
  return text ? text[0].toLocaleUpperCase('es') + text.slice(1).toLocaleLowerCase('es') : '';
}

function SubstituteIdentity({ part }: { part: Part }) {
  return (
    <>
      <strong>{sentenceCase(part.component)}</strong>
      <div className="family-plan-primary-code">
        <small>Código principal</small>
        <span>{part.code}</span>
        {part.is_active === false && <span className="cw-use-badge">Inactivo</span>}
      </div>
    </>
  );
}

type SubstituteState = ReturnType<typeof usePlanSubstitutes>;

function SubstituteCodes({ part, state }: { part: Part; state: SubstituteState }) {
  if (!state.codes.length) return <small>Sin sustitutos registrados.</small>;
  return (
    <div className="family-plan-substitute-list">
      {state.codes.map((code) => (
        <span key={code} className="family-plan-substitute-code">
          {code}
          {part.inactive_associated_codes?.includes(code) && <small>Inactivo</small>}
          <button
            type="button"
            aria-label={`Quitar sustituto ${code}`}
            onClick={() => state.removeCode(code)}
            disabled={state.blocked}
          >
            <X size={13} />
          </button>
        </span>
      ))}
    </div>
  );
}

function SubstituteInput({ part, state }: { part: Part; state: SubstituteState }) {
  return (
    <div className="family-plan-substitute-add">
      <input
        aria-label={`Código ERP sustituto de ${part.code}`}
        value={state.newCode}
        disabled={state.blocked}
        onChange={(event) => state.setNewCode(event.target.value.toUpperCase())}
        onKeyDown={(event) => {
          if (event.key === 'Enter') {
            event.preventDefault();
            state.addCode();
          }
        }}
        placeholder="Código ERP"
      />
      <button
        className="button secondary"
        type="button"
        onClick={state.addCode}
        disabled={state.blocked}
      >
        <Plus size={14} /> Agregar
      </button>
    </div>
  );
}

function SubstituteStatus({ state }: { state: SubstituteState }) {
  return (
    <>
      {state.error && <ErrorBox error={state.error} />}
      {state.saved && <small className="family-plan-substitute-saved">Sustitutos guardados.</small>}
      {state.changed && (
        <button
          className="button primary family-plan-substitute-save"
          type="button"
          onClick={() => state.save.mutate()}
          disabled={state.blocked}
        >
          {state.save.isPending ? 'Guardando…' : 'Guardar sustitutos'}
        </button>
      )}
    </>
  );
}

export function PlanSubstituteEditor({
  part,
  showIdentity = true,
}: {
  part: Part;
  showIdentity?: boolean;
}) {
  const state = usePlanSubstitutes(part);
  return (
    <div className="family-plan-substitute-editor">
      {showIdentity && <SubstituteIdentity part={part} />}
      <span className="family-plan-substitute-label">Sustitutos del plan</span>
      <SubstituteCodes part={part} state={state} />
      <SubstituteInput part={part} state={state} />
      <SubstituteStatus state={state} />
    </div>
  );
}

type IntervalContextProps = { family: string; vehicleCount: number; step: FamilyPlanSequenceStep };
function IntervalContext({ family, vehicleCount, step }: IntervalContextProps) {
  return (
    <>
      <section className="sequence-interval-context">
        <div>
          <span>Familia</span>
          <strong>{family}</strong>
        </div>
        <div>
          <span>Vehículos afectados</span>
          <strong>{number(vehicleCount)}</strong>
        </div>
      </section>
      <div className="sequence-interval-values">
        <div>
          <span>Valor vigente</span>
          <strong>{kilometers(step.interval_km)} km</strong>
        </div>
        <div>
          <span>Valor original del Excel</span>
          <strong>{kilometers(step.imported_interval_km)} km</strong>
        </div>
      </div>
    </>
  );
}

type IntervalState = ReturnType<typeof useSequenceInterval>;
function IntervalFields({ state }: { state: IntervalState }) {
  return (
    <>
      <label>
        Nuevo recorrido en km
        <input
          type="number"
          min="1"
          max={maxIntervalKm}
          step="1"
          value={state.intervalKm}
          onChange={(event) => state.changeInterval(event.target.value)}
          autoFocus
        />
        {state.showOriginalHint && (
          <small>Para volver al original, usa “Restaurar valor original”.</small>
        )}
      </label>
      <label>
        Motivo del cambio
        <textarea
          value={state.reason}
          onChange={(event) => state.changeReason(event.target.value)}
          placeholder="Ej.: ajuste aprobado del plan preventivo"
        />
      </label>
      <p className="sequence-interval-warning">
        Al guardar, el nuevo recorrido se aplicará al cálculo de esta familia. El Excel original no
        se modificará.
      </p>
      {state.error && <ErrorBox error={state.error} />}
    </>
  );
}

function IntervalButtons({
  state,
  close,
  overridden,
}: {
  state: IntervalState;
  close: () => void;
  overridden: boolean;
}) {
  return (
    <div className="form-actions component-actions sequence-interval-actions">
      {overridden && (
        <button
          className="button secondary restore-interval"
          type="button"
          disabled={!state.canRestore}
          onClick={state.restore}
        >
          <RotateCcw size={16} /> Restaurar valor original
        </button>
      )}
      <span />
      <button className="button secondary" type="button" onClick={close} disabled={state.busy}>
        Cancelar
      </button>
      <button
        className="button primary"
        type="button"
        disabled={!state.canSave}
        onClick={state.save}
      >
        {state.saving ? 'Guardando…' : 'Guardar y recalcular'}
      </button>
    </div>
  );
}

export function SequenceIntervalEditor({
  family,
  vehicleCount,
  step,
  onClose,
  onSaved,
}: IntervalContextProps & { onClose: () => void; onSaved: (message: string) => void }) {
  const state = useSequenceInterval(family, step, onSaved);
  const close = () => requestNavigation(onClose);
  return (
    <Modal
      title={`Recorrido ${step.current_maintenance} → ${step.next_maintenance}`}
      description="Kilómetros que debe recorrer el vehículo para pasar al siguiente MP"
      open
      onClose={close}
      busy={state.busy}
    >
      <div className="sequence-interval-editor">
        <IntervalContext family={family} vehicleCount={vehicleCount} step={step} />
        <IntervalFields state={state} />
        <IntervalButtons state={state} close={close} overridden={Boolean(step.override_version)} />
      </div>
    </Modal>
  );
}
