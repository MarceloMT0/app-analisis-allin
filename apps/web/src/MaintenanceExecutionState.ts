import type { MaintenancePlan } from './api';

export type ExecutionObservations = Record<number, string>;
type ExecutionDraft = { scope: string; observations: ExecutionObservations };

export const emptyExecution: ExecutionDraft = { scope: '', observations: {} };

export function executionScope(plan: MaintenancePlan) {
  return JSON.stringify([plan.padron, plan.batch_id, plan.family, plan.maintenance_type]);
}

export function executionObservations(draft: ExecutionDraft, scope: string) {
  return draft.scope === scope ? draft.observations : emptyExecution.observations;
}

export function recordExecutionObservation(
  draft: ExecutionDraft,
  scope: string,
  row: number,
  observation: string | null,
): ExecutionDraft {
  const observations = { ...executionObservations(draft, scope) };
  if (observation === null) delete observations[row];
  else observations[row] = observation;
  return { scope, observations };
}

export function submittedExecution(
  items: MaintenancePlan['items'],
  observations: ExecutionObservations,
) {
  return items.map(({ source_row }) => {
    const note = observations[source_row];
    return { source_row, completed: note === undefined, observation: note || null };
  });
}
