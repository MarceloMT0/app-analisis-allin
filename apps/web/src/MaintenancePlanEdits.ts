import { useEffect, useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { api, ApiError, type FamilyPlanSequenceStep } from './api';
import type { Part } from './MaintenancePlanQuery';
import { useDraft } from './NavigationGuard';

function isUncertain(error: unknown) {
  return error instanceof ApiError && error.uncertain;
}

function substitutionChanged(codes: string[], stored?: string[]) {
  return JSON.stringify([...codes].sort()) !== JSON.stringify([...(stored ?? [])].sort());
}

function invalidSubstitute(code: string, primary: string, existing: string[]) {
  return !code || code === primary || existing.includes(code);
}

const substitutionError = 'Indica un código distinto del principal y de los sustitutos existentes.';

export function usePlanSubstitutes(part: Part) {
  const client = useQueryClient();
  const [codes, setCodes] = useState<string[]>(part.associated_codes ?? []);
  const [newCode, setNewCode] = useState('');
  const [error, setError] = useState<Error | null>(null);
  const [saved, setSaved] = useState(false);
  const changed = substitutionChanged(codes, part.associated_codes);
  const releaseDraft = useDraft(changed || Boolean(newCode));

  useEffect(() => {
    setCodes(part.associated_codes ?? []);
    setSaved(false);
  }, [part.associated_codes, part.substitution_version]);

  const save = useMutation({
    mutationFn: () =>
      api('/componentes/planes/sustitutos', {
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
  const blocked = save.isPending || isUncertain(error);

  function addCode() {
    if (blocked) return;
    const value = newCode.trim().toUpperCase();
    if (invalidSubstitute(value, part.code, codes)) {
      setError(new ApiError(substitutionError));
      return;
    }
    setCodes((current) => [...current, value].sort());
    setNewCode('');
    setError(null);
    setSaved(false);
  }

  function removeCode(code: string) {
    setCodes((current) => current.filter((value) => value !== code));
    setSaved(false);
  }

  return {
    codes,
    newCode,
    setNewCode,
    error,
    saved,
    changed,
    blocked,
    addCode,
    removeCode,
    save,
  };
}

export const maxIntervalKm = 10_000_000;
const intervalPath = '/componentes/planes/secuencia/intervalo';
const intervalActions = {
  save: {
    path: intervalPath,
    success: 'Kilometraje del plan actualizado. Se inició el recálculo.',
  },
  restore: {
    path: intervalPath + '/restaurar',
    success: 'Se restauró el kilometraje original y se inició el recálculo.',
  },
};
type IntervalAction = keyof typeof intervalActions;

function acceptableInterval(km: number, step: FamilyPlanSequenceStep) {
  return (
    km > 0 && km <= maxIntervalKm && km !== step.interval_km && km !== step.imported_interval_km
  );
}

function intervalChange(
  action: IntervalAction,
  family: string,
  step: FamilyPlanSequenceStep,
  reason: string,
  interval: number,
) {
  const values = {
    family,
    current_maintenance: step.current_maintenance,
    next_maintenance: step.next_maintenance,
    reason,
    expected_version: step.override_version,
    recalculate: true,
  };
  return api<FamilyPlanSequenceStep>(intervalActions[action].path, {
    method: 'POST',
    body: JSON.stringify(action === 'save' ? { ...values, interval_km: interval } : values),
  });
}

export function useSequenceInterval(
  family: string,
  step: FamilyPlanSequenceStep,
  onSaved: (message: string) => void,
) {
  const original = String(step.interval_km);
  const [intervalKm, setIntervalKm] = useState(original);
  const [reason, setReason] = useState('');
  const [error, setError] = useState<Error | null>(null);
  const parsedInterval = Number(intervalKm);
  const releaseDraft = useDraft(intervalKm !== original || Boolean(reason));

  const mutation = useMutation({
    mutationFn: (action: IntervalAction) =>
      intervalChange(action, family, step, reason, parsedInterval),
    onSuccess: (_, action) => {
      releaseDraft();
      onSaved(intervalActions[action].success);
    },
    onError: (value) => setError(value as Error),
  });
  const busy = mutation.isPending;
  const blocked = busy || isUncertain(mutation.error);
  const validReason = reason.trim().length >= 3;

  return {
    intervalKm,
    reason,
    error,
    busy,
    saving: busy && mutation.variables === 'save',
    showOriginalHint:
      parsedInterval === step.imported_interval_km && Boolean(step.override_version),
    canSave: !blocked && validReason && acceptableInterval(parsedInterval, step),
    canRestore: !blocked && validReason,
    changeInterval: (value: string) => {
      setIntervalKm(value);
      setError(null);
    },
    changeReason: (value: string) => {
      setReason(value);
      setError(null);
    },
    save: () => mutation.mutate('save'),
    restore: () => mutation.mutate('restore'),
  };
}
