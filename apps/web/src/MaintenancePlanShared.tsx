import { kilometers } from './distanceFormat';
import { useEffect, useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Plus, RotateCcw, X } from 'lucide-react';
import {
  api,
  ApiError,
  number,
  type FamilyPlanPanel,
  type FamilyPlanComponentActivity,
  type FamilyPlanSequenceStep,
} from './api';
import { ErrorBox, Modal } from './ui';
import { useDraft } from './NavigationGuard';
import { requestNavigation } from './navigationBlocker';

function sentenceCase(value: string) {
  const text = value.trim();
  return text ? text[0].toLocaleUpperCase('es') + text.slice(1).toLocaleLowerCase('es') : '';
}

export function PlanCycle({
  data,
  activeMp,
  setMp,
  editInterval,
}: {
  data: FamilyPlanPanel;
  activeMp: string;
  setMp: (value: string) => void;
  editInterval: (step: FamilyPlanSequenceStep) => void;
}) {
  const lastSequenceStep = data.sequence_steps.at(-1);
  return (
    <section className="family-plan-flow" aria-labelledby="family-plan-flow-title">
      <div className="family-plan-block-heading">
        <h3 id="family-plan-flow-title">Cómo avanza el plan</h3>
      </div>
      {data.sequence_steps.length ? (
        <div className="family-plan-sequence" aria-label="Secuencia ordinaria de mantenimientos">
          {data.sequence_steps.map((step) => (
            <div
              className="family-plan-sequence-step"
              key={`${step.current_maintenance}-${step.next_maintenance}`}
            >
              <button
                className={`family-plan-node ${activeMp === step.current_maintenance ? 'selected' : ''}`}
                onClick={() => setMp(step.current_maintenance)}
              >
                {step.current_maintenance}
              </button>
              <span className="family-plan-transition">
                <button
                  className={`family-plan-interval-button ${step.override_version ? 'overridden' : ''}`}
                  type="button"
                  aria-label={`Editar recorrido de ${step.current_maintenance} a ${step.next_maintenance}`}
                  onClick={() => editInterval(step)}
                >
                  <strong>{kilometers(step.interval_km)} km</strong>
                  <small>{step.override_version ? 'Modificado' : 'Editar'}</small>
                </button>
                <i aria-hidden="true">→</i>
              </span>
            </div>
          ))}
          {lastSequenceStep && (
            <button
              className="family-plan-node family-plan-cycle-return"
              aria-label={`El ciclo vuelve a ${lastSequenceStep.next_maintenance}`}
              onClick={() => setMp(lastSequenceStep.next_maintenance)}
            >
              {lastSequenceStep.next_maintenance}
            </button>
          )}
        </div>
      ) : (
        <p className="family-plan-missing">Esta familia no tiene una secuencia ordinaria válida.</p>
      )}
      {!!data.sequence_steps.length && (
        <p className="family-plan-cycle-help">
          El ciclo vuelve a {lastSequenceStep?.next_maintenance} y continúa siguiendo el kilometraje
          indicado entre mantenimientos.
        </p>
      )}
    </section>
  );
}

export function PlanSubstituteEditor({
  part,
  showIdentity = true,
}: {
  part: FamilyPlanComponentActivity['parts'][number];
  showIdentity?: boolean;
}) {
  const client = useQueryClient();
  const [codes, setCodes] = useState<string[]>(part.associated_codes ?? []);
  const [newCode, setNewCode] = useState('');
  const [error, setError] = useState<Error | null>(null);
  const [saved, setSaved] = useState(false);
  const currentCodes = part.associated_codes ?? [];
  const changed = [...codes].sort().join('|') !== [...currentCodes].sort().join('|');
  const releaseDraft = useDraft(changed || Boolean(newCode));

  useEffect(() => {
    setCodes(part.associated_codes ?? []);
    setSaved(false);
  }, [part.associated_codes, part.substitution_version]);

  const save = useMutation({
    mutationFn: () =>
      api(`/componentes/planes/sustitutos`, {
        method: 'POST',
        body: JSON.stringify({
          primary_code: part.code,
          substitute_codes: codes,
          expected_version: part.substitution_version ?? null,
        }),
      }),
    onSuccess: () => {
      releaseDraft();
      setError(null);
      setSaved(true);
      void client.invalidateQueries({ queryKey: ['component-family-plans'] });
    },
    onError: (value) => setError(value as Error),
  });
  const blocked = save.isPending || (error instanceof ApiError && error.uncertain);

  function addCode() {
    if (blocked) return;
    const value = newCode.trim().toUpperCase();
    if (!value || value === part.code || codes.includes(value)) {
      setError(
        new ApiError('Indica un código distinto del principal y de los sustitutos existentes.'),
      );
      return;
    }
    setCodes((current) => [...current, value].sort());
    setNewCode('');
    setError(null);
    setSaved(false);
  }

  return (
    <div className="family-plan-substitute-editor">
      {showIdentity && (
        <>
          <strong>{sentenceCase(part.component)}</strong>
          <div className="family-plan-primary-code">
            <small>Código principal</small>
            <span>{part.code}</span>
            {part.is_active === false && <span className="cw-use-badge">Inactivo</span>}
          </div>
        </>
      )}
      <span className="family-plan-substitute-label">Sustitutos del plan</span>
      {codes.length ? (
        <div className="family-plan-substitute-list">
          {codes.map((code) => (
            <span key={code} className="family-plan-substitute-code">
              {code}
              {part.inactive_associated_codes?.includes(code) && <small>Inactivo</small>}
              <button
                type="button"
                aria-label={`Quitar sustituto ${code}`}
                onClick={() => {
                  setCodes((current) => current.filter((value) => value !== code));
                  setSaved(false);
                }}
                disabled={blocked}
              >
                <X size={13} />
              </button>
            </span>
          ))}
        </div>
      ) : (
        <small>Sin sustitutos registrados.</small>
      )}
      <div className="family-plan-substitute-add">
        <input
          aria-label={`Código ERP sustituto de ${part.code}`}
          value={newCode}
          disabled={blocked}
          onChange={(event) => setNewCode(event.target.value.toUpperCase())}
          onKeyDown={(event) => {
            if (event.key === 'Enter') {
              event.preventDefault();
              addCode();
            }
          }}
          placeholder="Código ERP"
        />
        <button className="button secondary" type="button" onClick={addCode} disabled={blocked}>
          <Plus size={14} /> Agregar
        </button>
      </div>
      {error && <ErrorBox error={error} />}
      {saved && <small className="family-plan-substitute-saved">Sustitutos guardados.</small>}
      {changed && (
        <button
          className="button primary family-plan-substitute-save"
          type="button"
          onClick={() => save.mutate()}
          disabled={blocked}
        >
          {save.isPending ? 'Guardando…' : 'Guardar sustitutos'}
        </button>
      )}
    </div>
  );
}

export function SequenceIntervalEditor({
  family,
  vehicleCount,
  step,
  onClose,
  onSaved,
}: {
  family: string;
  vehicleCount: number;
  step: FamilyPlanSequenceStep;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const [intervalKm, setIntervalKm] = useState(String(step.interval_km));
  const [reason, setReason] = useState('');
  const [error, setError] = useState<Error | null>(null);
  const parsedInterval = Number(intervalKm);
  const releaseDraft = useDraft(intervalKm !== String(step.interval_km) || Boolean(reason));
  const close = () => requestNavigation(onClose);

  const save = useMutation({
    mutationFn: () =>
      api<FamilyPlanSequenceStep>('/componentes/planes/secuencia/intervalo', {
        method: 'POST',
        body: JSON.stringify({
          family,
          current_maintenance: step.current_maintenance,
          next_maintenance: step.next_maintenance,
          interval_km: parsedInterval,
          reason,
          expected_version: step.override_version,
          recalculate: true,
        }),
      }),
    onSuccess: () => {
      releaseDraft();
      onSaved('Kilometraje del plan actualizado. Se inició el recálculo.');
    },
    onError: (value) => setError(value as Error),
  });
  const restore = useMutation({
    mutationFn: () =>
      api<FamilyPlanSequenceStep>('/componentes/planes/secuencia/intervalo/restaurar', {
        method: 'POST',
        body: JSON.stringify({
          family,
          current_maintenance: step.current_maintenance,
          next_maintenance: step.next_maintenance,
          reason,
          expected_version: step.override_version,
          recalculate: true,
        }),
      }),
    onSuccess: () => {
      releaseDraft();
      onSaved('Se restauró el kilometraje original y se inició el recálculo.');
    },
    onError: (value) => setError(value as Error),
  });
  const busy = save.isPending || restore.isPending;
  const uncertain = [save.error, restore.error].some(
    (value) => value instanceof ApiError && value.uncertain,
  );
  const canSave =
    Number.isFinite(parsedInterval) &&
    parsedInterval > 0 &&
    parsedInterval !== step.interval_km &&
    parsedInterval !== step.imported_interval_km &&
    reason.trim().length >= 3;

  return (
    <Modal
      title={`Recorrido ${step.current_maintenance} → ${step.next_maintenance}`}
      description="Kilómetros que debe recorrer el vehículo para pasar al siguiente MP"
      open
      onClose={close}
      busy={busy}
    >
      <div className="sequence-interval-editor">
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
        <label>
          Nuevo recorrido en km
          <input
            type="number"
            min="1"
            max="10000000"
            step="1"
            value={intervalKm}
            onChange={(event) => {
              setIntervalKm(event.target.value);
              setError(null);
            }}
            autoFocus
          />
          {parsedInterval === step.imported_interval_km && step.override_version && (
            <small>Para volver al original, usa “Restaurar valor original”.</small>
          )}
        </label>
        <label>
          Motivo del cambio
          <textarea
            value={reason}
            onChange={(event) => {
              setReason(event.target.value);
              setError(null);
            }}
            placeholder="Ej.: ajuste aprobado del plan preventivo"
          />
        </label>
        <p className="sequence-interval-warning">
          Al guardar, el nuevo recorrido se aplicará al cálculo de esta familia. El Excel original
          no se modificará.
        </p>
        {error && <ErrorBox error={error} />}
        <div className="form-actions component-actions sequence-interval-actions">
          {step.override_version && (
            <button
              className="button secondary restore-interval"
              type="button"
              disabled={busy || uncertain || reason.trim().length < 3}
              onClick={() => restore.mutate()}
            >
              <RotateCcw size={16} /> Restaurar valor original
            </button>
          )}
          <span />
          <button className="button secondary" type="button" onClick={close} disabled={busy}>
            Cancelar
          </button>
          <button
            className="button primary"
            type="button"
            disabled={!canSave || busy || uncertain}
            onClick={() => save.mutate()}
          >
            {save.isPending ? 'Guardando…' : 'Guardar y recalcular'}
          </button>
        </div>
      </div>
    </Modal>
  );
}
