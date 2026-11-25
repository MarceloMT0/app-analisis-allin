import { useId, useState } from 'react';
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus } from 'lucide-react';
import { workspaceApi } from './componentWorkspaceApi';
import { textSearch } from './textSearch';
import { Empty, ErrorBox } from './ui';

type PlanItem = {
  source_row: number;
  code: string;
  activity: string;
  activity_types: string[];
  quantity: number | null;
  unit: string;
  source: 'imported' | 'manual';
};
type Activity = { activity: string; activity_type: string };
type PlanSlot = {
  batch_key: string;
  families: Record<string, string[]>;
  family: string;
  maintenance_type: string;
  included: boolean;
  excluded: boolean;
  items: PlanItem[];
  version: number | null;
  mp_versions: Record<string, number | null>;
  activities: Activity[];
};
type Draft = {
  source: 'existing' | 'new';
  existing: string;
  search: string;
  code: string;
  activity: string;
  type: string;
  quantity: string;
  unit: string;
  mps: string[] | null;
};
const newDraft = (): Draft => ({
  source: 'existing',
  existing: '',
  search: '',
  code: '',
  activity: '',
  type: 'CAMBIO',
  quantity: '',
  unit: '',
  mps: null,
});
const activityTypes = ['CAMBIO', 'INSPECCIÓN', 'LIMPIEZA', 'LUBRICACIÓN', 'AJUSTE'];

type PlanScope = { component: string; system: string };
type PlanSelection = { family: string; maintenance_type: string };
type PlanProduct = { code: string; description: string };
type PlanOperation = {
  selected: PlanSlot;
  included: boolean;
  activity?: Activity;
  mps?: string[];
};

function activityValue(activity: Activity) {
  return JSON.stringify([activity.activity, activity.activity_type]);
}

function planActivityItem(activity: Activity, draft: Draft) {
  return {
    ...activity,
    code: draft.code,
    activity_source: draft.source,
    quantity: draft.quantity ? Number(draft.quantity) : null,
    unit: draft.unit,
  };
}

function updatePlanSlot(scope: PlanScope, operation: PlanOperation, draft: Draft) {
  const { selected, included, activity, mps } = operation;
  const [first, ...others] = mps ?? [selected.maintenance_type];
  return workspaceApi<PlanSlot>('/plan', {
    method: 'PUT',
    body: JSON.stringify({
      ...scope,
      included,
      family: selected.family,
      maintenance_type: first,
      expected_batch_key: selected.batch_key,
      expected_version: selected.mp_versions[first],
      additional_mp_versions: Object.fromEntries(
        others.map((mp) => [mp, selected.mp_versions[mp]]),
      ),
      items: activity ? [planActivityItem(activity, draft)] : [],
    }),
  });
}

function planNotice(operation: PlanOperation, updated: PlanSlot) {
  if (operation.activity) return 'Actividad guardada. Recálculo programado.';
  return updated.included
    ? 'Componente incluido. Recálculo programado.'
    : 'Componente quitado. Recálculo programado.';
}

function useWorkspacePlan(scope: PlanScope, onSaved: (message: string) => Promise<void>) {
  const client = useQueryClient();
  const [selection, setSelection] = useState<PlanSelection>({ family: '', maintenance_type: '' });
  const [draft, setDraft] = useState(newDraft);
  const [adding, setAdding] = useState(false);
  const prefix = ['component-plan', scope.component, scope.system];
  const key = [...prefix, selection.family, selection.maintenance_type];
  const query = useQuery({
    queryKey: key,
    queryFn: ({ signal }) =>
      workspaceApi<PlanSlot>('/plan?' + new URLSearchParams({ ...scope, ...selection }), {
        signal,
      }),
    placeholderData: keepPreviousData,
  });
  const save = useMutation({
    mutationFn: (operation: PlanOperation) => updatePlanSlot(scope, operation, draft),
    onSuccess: async (updated, operation) => {
      const next = { family: updated.family, maintenance_type: updated.maintenance_type };
      client.setQueryData([...prefix, next.family, next.maintenance_type], updated);
      setSelection(next);
      closeForm();
      await Promise.all([
        client.invalidateQueries({ queryKey: prefix }),
        onSaved(planNotice(operation, updated)),
      ]);
    },
    retry: false,
  });

  function closeForm() {
    setAdding(false);
    setDraft(newDraft());
  }
  function cancel() {
    closeForm();
    save.reset();
  }
  function select(family: string, maintenance_type: string) {
    setSelection({ family, maintenance_type });
    cancel();
  }
  function begin(hasExisting: boolean) {
    setDraft({ ...newDraft(), source: hasExisting ? 'existing' : 'new' });
    setAdding(true);
    save.reset();
  }
  function update(change: Partial<Draft>) {
    setDraft((current) => ({ ...current, ...change }));
  }
  function retry() {
    save.reset();
    void query.refetch();
  }

  return { query, save, selection, draft, adding, select, begin, update, cancel, retry };
}

type PlanModel = ReturnType<typeof useWorkspacePlan>;
type UpdateDraft = PlanModel['update'];

function visiblePlanSelection(slot: PlanSlot, selection: PlanSelection) {
  const family = selection.family || slot.family;
  const mpOptions = slot.families[family] ?? [];
  const suggested = slot.family === family ? slot.maintenance_type : mpOptions[0];
  return { family, mpOptions, maintenance: selection.maintenance_type || suggested };
}

function PlanSelectionFields({
  slot,
  model,
  visible,
}: {
  slot: PlanSlot;
  model: PlanModel;
  visible: ReturnType<typeof visiblePlanSelection>;
}) {
  const { family, maintenance, mpOptions } = visible;
  return (
    <div className="form-grid cw-plan-fields">
      <label>
        Familia
        <select
          value={family}
          disabled={model.save.isPending}
          onChange={(event) => model.select(event.target.value, '')}
        >
          {Object.keys(slot.families).map((name) => (
            <option key={name}>{name}</option>
          ))}
        </select>
      </label>
      <label>
        MP
        <select
          value={maintenance}
          disabled={model.save.isPending}
          onChange={(event) => model.select(family, event.target.value)}
        >
          {mpOptions.map((mp) => (
            <option key={mp}>{mp}</option>
          ))}
        </select>
      </label>
    </div>
  );
}

function planStatus(slot: PlanSlot) {
  if (slot.included) return 'Incluido en este MP';
  return slot.excluded ? 'Quitado de este MP' : 'Sin actividades en este MP';
}

function PlanMembership({ slot, save }: { slot: PlanSlot; save: PlanModel['save'] }) {
  return (
    <div className="cw-plan-status">
      <h3>{planStatus(slot)}</h3>
      {slot.items.length > 0 && (
        <button
          className="button secondary"
          disabled={save.isPending}
          onClick={() => save.mutate({ selected: slot, included: !slot.included })}
        >
          {slot.included ? 'Quitar del plan' : 'Volver a incluir'}
        </button>
      )}
    </div>
  );
}

function PlanLine({ item }: { item: PlanItem }) {
  return (
    <li>
      <div>
        <strong>{item.activity || item.activity_types.join(' · ') || item.code}</strong>
        <small>
          {[
            item.code,
            ...item.activity_types,
            item.source === 'manual' ? 'Allin' : 'Plan importado',
          ].join(' · ')}
        </small>
      </div>
      {item.quantity !== null ? [item.quantity, item.unit].filter(Boolean).join(' ') : null}
    </li>
  );
}

function matchingPlanActivities(activities: Activity[], selected: string, search: string) {
  const matches = textSearch(search, { ignoreAccents: true });
  return activities.filter(
    (option) =>
      activityValue(option) === selected || matches.fields([option.activity, option.activity_type]),
  );
}

function ExistingPlanActivity({
  activities,
  draft,
  update,
}: {
  activities: Activity[];
  draft: Draft;
  update: UpdateDraft;
}) {
  const options = matchingPlanActivities(activities, draft.existing, draft.search);
  return (
    <>
      {activities.length > 12 && (
        <label>
          Buscar actividad
          <input
            type="search"
            value={draft.search}
            onChange={(event) => update({ search: event.target.value })}
          />
        </label>
      )}
      <label>
        Actividad existente
        <select
          required
          value={draft.existing}
          onChange={(event) => update({ existing: event.target.value })}
        >
          <option value="">
            {options.length ? 'Selecciona una actividad' : 'Sin coincidencias'}
          </option>
          {options.map((option) => (
            <option key={activityValue(option)} value={activityValue(option)}>
              {option.activity} · {option.activity_type}
            </option>
          ))}
        </select>
      </label>
    </>
  );
}

function NewPlanActivity({ draft, update }: { draft: Draft; update: UpdateDraft }) {
  const typeList = useId();
  return (
    <>
      <label>
        Actividad
        <input
          required
          maxLength={500}
          value={draft.activity}
          onChange={(event) => update({ activity: event.target.value })}
        />
      </label>
      <label>
        Tipo de actividad
        <input
          required
          list={typeList}
          maxLength={200}
          value={draft.type}
          onChange={(event) => update({ type: event.target.value })}
        />
        <datalist id={typeList}>
          {activityTypes.map((type) => (
            <option key={type} value={type} />
          ))}
        </datalist>
      </label>
    </>
  );
}

function PlanActivitySource({
  activities,
  draft,
  update,
}: {
  activities: Activity[];
  draft: Draft;
  update: UpdateDraft;
}) {
  return (
    <>
      <label>
        Origen de la actividad
        <select
          value={draft.source}
          onChange={(event) =>
            update({ source: event.target.value === 'existing' ? 'existing' : 'new' })
          }
        >
          <option value="existing" disabled={!activities.length}>
            Usar una actividad existente
          </option>
          <option value="new">Crear una actividad</option>
        </select>
      </label>
      {draft.source === 'existing' ? (
        <ExistingPlanActivity activities={activities} draft={draft} update={update} />
      ) : (
        <NewPlanActivity draft={draft} update={update} />
      )}
    </>
  );
}

function PlanActivityProduct({
  codes,
  changing,
  draft,
  update,
}: {
  codes: PlanProduct[];
  changing: boolean;
  draft: Draft;
  update: UpdateDraft;
}) {
  return (
    <>
      <label>
        Código de producto
        <select
          required
          value={draft.code}
          onChange={(event) => update({ code: event.target.value })}
        >
          <option value="">Selecciona un código</option>
          {codes.map((code) => (
            <option key={code.code} value={code.code}>
              {[code.code, code.description].filter(Boolean).join(' · ')}
            </option>
          ))}
        </select>
      </label>
      <label>
        Cantidad
        <input
          type="number"
          min="0.000001"
          max="1000000"
          step="any"
          required={changing}
          value={draft.quantity}
          onChange={(event) => update({ quantity: event.target.value })}
        />
      </label>
      <label>
        Unidad
        <input
          maxLength={40}
          value={draft.unit}
          onChange={(event) => update({ unit: event.target.value })}
        />
      </label>
    </>
  );
}

function nextPlanMps(options: string[], selected: string[], mp: string, checked: boolean) {
  if (!checked) return selected.filter((option) => option !== mp);
  return options.filter((option) => option === mp || selected.includes(option));
}

function PlanMpChecklist({
  options,
  mps,
  busy,
  update,
}: {
  options: string[];
  mps: string[];
  busy: boolean;
  update: UpdateDraft;
}) {
  return (
    <fieldset className="cw-plan-mps" disabled={busy}>
      <legend>¿En qué MP se realiza?</legend>
      <div>
        {options.map((mp) => (
          <label key={mp}>
            <input
              type="checkbox"
              checked={mps.includes(mp)}
              onChange={(event) =>
                update({ mps: nextPlanMps(options, mps, mp, event.target.checked) })
              }
            />
            {mp}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

function draftPlanActivity(activities: Activity[], draft: Draft) {
  if (draft.source === 'new') return { activity: draft.activity, activity_type: draft.type };
  return activities.find((activity) => activityValue(activity) === draft.existing);
}

function requiresChangeQuantity(activity?: Activity) {
  return Boolean(
    activity?.activity_type
      .toUpperCase()
      .split('|')
      .some((type) => type.trim() === 'CAMBIO'),
  );
}

function PlanActivityDraft({
  slot,
  options,
  codes,
  model,
}: {
  slot: PlanSlot;
  options: string[];
  codes: PlanProduct[];
  model: PlanModel;
}) {
  const { draft, update, cancel, save } = model;
  const activity = draftPlanActivity(slot.activities, draft);
  const mps = draft.mps ?? [slot.maintenance_type];
  return (
    <form
      className="form cw-plan-form"
      onSubmit={(event) => {
        event.preventDefault();
        if (activity && mps.length) save.mutate({ selected: slot, included: true, activity, mps });
      }}
    >
      <fieldset disabled={save.isPending} className="cw-plan-draft">
        <legend>Asociar actividad</legend>
        <div className="form-grid">
          <PlanActivitySource activities={slot.activities} draft={draft} update={update} />
          <PlanActivityProduct
            codes={codes}
            changing={requiresChangeQuantity(activity)}
            draft={draft}
            update={update}
          />
        </div>
      </fieldset>
      <PlanMpChecklist options={options} mps={mps} busy={save.isPending} update={update} />
      <div className="cw-inline-actions">
        <button
          type="button"
          className="button secondary"
          disabled={save.isPending}
          onClick={cancel}
        >
          Cancelar
        </button>
        <button className="button primary" disabled={save.isPending || !mps.length}>
          Guardar e incluir
        </button>
      </div>
    </form>
  );
}

function PlanSlotDetails({
  slot,
  codes,
  mpOptions,
  model,
}: {
  slot: PlanSlot;
  codes: PlanProduct[];
  mpOptions: string[];
  model: PlanModel;
}) {
  const { save, query, adding, begin, retry } = model;
  if (query.isPlaceholderData) return <p role="status">Cargando actividades…</p>;
  return (
    <>
      <PlanMembership slot={slot} save={save} />
      {save.error && <ErrorBox error={save.error} retry={retry} />}
      {slot.items.length > 0 && (
        <ul className="cw-plan-items">
          {slot.items.map((item) => (
            <PlanLine key={item.source_row} item={item} />
          ))}
        </ul>
      )}
      {adding ? (
        <PlanActivityDraft slot={slot} codes={codes} options={mpOptions} model={model} />
      ) : (
        <button
          className="button secondary cw-add-exception"
          disabled={save.isPending || !codes.length}
          onClick={() => begin(Boolean(slot.activities.length))}
        >
          <Plus size={17} /> Asociar actividad
        </button>
      )}
    </>
  );
}

export function WorkspacePlan({
  component,
  system,
  codes,
  onSaved,
}: PlanScope & {
  codes: PlanProduct[];
  onSaved: (message: string) => Promise<void>;
}) {
  const model = useWorkspacePlan({ component, system }, onSaved);
  const { query, selection } = model;
  if (query.error) return <ErrorBox error={query.error} retry={() => void query.refetch()} />;
  const slot = query.data;
  if (!slot) return <Empty title="Cargando plan preventivo…" />;
  if (!slot.family) return <Empty title="El lote no tiene familias con un MP definido." />;
  const visible = visiblePlanSelection(slot, selection);
  return (
    <div className="cw-frequency-container cw-plan">
      <PlanSelectionFields slot={slot} model={model} visible={visible} />
      <PlanSlotDetails slot={slot} codes={codes} mpOptions={visible.mpOptions} model={model} />
    </div>
  );
}
