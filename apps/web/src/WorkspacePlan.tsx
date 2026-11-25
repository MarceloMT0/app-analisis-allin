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

export function WorkspacePlan({
  component,
  system,
  codes,
  onSaved,
}: {
  component: string;
  system: string;
  codes: { code: string; description: string }[];
  onSaved: (message: string) => Promise<void>;
}) {
  const client = useQueryClient();
  const typeList = useId();
  const [selection, setSelection] = useState({ family: '', maintenance_type: '' });
  const [draft, setDraft] = useState(newDraft);
  const [adding, setAdding] = useState(false);
  const prefix = ['component-plan', component, system];
  const key = [...prefix, selection.family, selection.maintenance_type];
  const query = useQuery({
    queryKey: key,
    queryFn: ({ signal }) =>
      workspaceApi<PlanSlot>('/plan?' + new URLSearchParams({ component, system, ...selection }), {
        signal,
      }),
    placeholderData: keepPreviousData,
  });
  const slot = query.data;
  const save = useMutation({
    mutationFn: ({
      selected,
      included,
      activity,
      mps,
    }: {
      selected: PlanSlot;
      included: boolean;
      activity?: Activity;
      mps?: string[];
    }) => {
      const [first, ...others] = mps ?? [selected.maintenance_type];
      return workspaceApi<PlanSlot>('/plan', {
        method: 'PUT',
        body: JSON.stringify({
          component,
          system,
          included,
          family: selected.family,
          maintenance_type: first,
          expected_batch_key: selected.batch_key,
          expected_version: selected.mp_versions[first],
          additional_mp_versions: Object.fromEntries(
            others.map((mp) => [mp, selected.mp_versions[mp]]),
          ),
          items: activity
            ? [
                {
                  ...activity,
                  code: draft.code,
                  activity_source: draft.source,
                  quantity: draft.quantity ? Number(draft.quantity) : null,
                  unit: draft.unit,
                },
              ]
            : [],
        }),
      });
    },
    onSuccess: async (updated, operation) => {
      const next = { family: updated.family, maintenance_type: updated.maintenance_type };
      client.setQueryData([...prefix, next.family, next.maintenance_type], updated);
      setSelection(next);
      setAdding(false);
      setDraft(newDraft());
      await Promise.all([
        client.invalidateQueries({ queryKey: prefix }),
        onSaved(
          operation.activity
            ? 'Actividad guardada. Recálculo programado.'
            : updated.included
              ? 'Componente incluido. Recálculo programado.'
              : 'Componente quitado. Recálculo programado.',
        ),
      ]);
    },
    retry: false,
  });
  function select(family: string, maintenance_type: string) {
    setSelection({ family, maintenance_type });
    setAdding(false);
    setDraft(newDraft());
    save.reset();
  }
  function update(change: Partial<Draft>) {
    setDraft((current) => ({ ...current, ...change }));
  }
  if (query.error) return <ErrorBox error={query.error} retry={() => void query.refetch()} />;
  if (!slot) return <Empty title="Cargando plan preventivo…" />;
  if (!slot.family) return <Empty title="El lote no tiene familias con un MP definido." />;
  const family = selection.family || slot.family;
  const mpOptions = slot.families[family] ?? [];
  const maintenance =
    selection.maintenance_type || (slot.family === family ? slot.maintenance_type : mpOptions[0]);
  const draftMps = draft.mps ?? [slot.maintenance_type];
  const activity =
    draft.source === 'existing'
      ? slot.activities.find((option) => activityValue(option) === draft.existing)
      : { activity: draft.activity, activity_type: draft.type };
  const matchesActivity = textSearch(draft.search, { ignoreAccents: true });
  const activityOptions = slot.activities.filter(
    (option) =>
      activityValue(option) === draft.existing ||
      matchesActivity.fields([option.activity, option.activity_type]),
  );
  const changing = activity?.activity_type
    .toUpperCase()
    .split('|')
    .some((type) => type.trim() === 'CAMBIO');

  return (
    <div className="cw-frequency-container cw-plan">
      <div className="form-grid cw-plan-fields">
        <label>
          Familia
          <select
            value={family}
            disabled={save.isPending}
            onChange={(e) => select(e.target.value, '')}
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
            disabled={save.isPending}
            onChange={(e) => select(family, e.target.value)}
          >
            {mpOptions.map((mp) => (
              <option key={mp}>{mp}</option>
            ))}
          </select>
        </label>
      </div>
      {query.isPlaceholderData ? (
        <p role="status">Cargando actividades…</p>
      ) : (
        <>
          <div className="cw-plan-status">
            <h3>
              {slot.included
                ? 'Incluido en este MP'
                : slot.excluded
                  ? 'Quitado de este MP'
                  : 'Sin actividades en este MP'}
            </h3>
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
          {save.error && (
            <ErrorBox
              error={save.error}
              retry={() => {
                save.reset();
                void query.refetch();
              }}
            />
          )}
          {slot.items.length > 0 && (
            <ul className="cw-plan-items">
              {slot.items.map((item) => (
                <li key={item.source_row}>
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
                  {item.quantity !== null
                    ? [item.quantity, item.unit].filter(Boolean).join(' ')
                    : null}
                </li>
              ))}
            </ul>
          )}
          {adding ? (
            <form
              className="form cw-plan-form"
              onSubmit={(e) => {
                e.preventDefault();
                if (activity && draftMps.length)
                  save.mutate({ selected: slot, included: true, activity, mps: draftMps });
              }}
            >
              <fieldset disabled={save.isPending} className="cw-plan-draft">
                <legend>Asociar actividad</legend>
                <div className="form-grid">
                  <label>
                    Origen de la actividad
                    <select
                      value={draft.source}
                      onChange={(e) =>
                        update({ source: e.target.value === 'existing' ? 'existing' : 'new' })
                      }
                    >
                      <option value="existing" disabled={!slot.activities.length}>
                        Usar una actividad existente
                      </option>
                      <option value="new">Crear una actividad</option>
                    </select>
                  </label>
                  {draft.source === 'existing' ? (
                    <>
                      {slot.activities.length > 12 && (
                        <label>
                          Buscar actividad
                          <input
                            type="search"
                            value={draft.search}
                            onChange={(e) => update({ search: e.target.value })}
                          />
                        </label>
                      )}
                      <label>
                        Actividad existente
                        <select
                          required
                          value={draft.existing}
                          onChange={(e) => update({ existing: e.target.value })}
                        >
                          <option value="">
                            {activityOptions.length
                              ? 'Selecciona una actividad'
                              : 'Sin coincidencias'}
                          </option>
                          {activityOptions.map((option) => (
                            <option key={activityValue(option)} value={activityValue(option)}>
                              {option.activity} · {option.activity_type}
                            </option>
                          ))}
                        </select>
                      </label>
                    </>
                  ) : (
                    <>
                      <label>
                        Actividad
                        <input
                          required
                          maxLength={500}
                          value={draft.activity}
                          onChange={(e) => update({ activity: e.target.value })}
                        />
                      </label>
                      <label>
                        Tipo de actividad
                        <input
                          required
                          list={typeList}
                          maxLength={200}
                          value={draft.type}
                          onChange={(e) => update({ type: e.target.value })}
                        />
                        <datalist id={typeList}>
                          {activityTypes.map((type) => (
                            <option key={type} value={type} />
                          ))}
                        </datalist>
                      </label>
                    </>
                  )}
                  <label>
                    Código de producto
                    <select
                      required
                      value={draft.code}
                      onChange={(e) => update({ code: e.target.value })}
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
                      onChange={(e) => update({ quantity: e.target.value })}
                    />
                  </label>
                  <label>
                    Unidad
                    <input
                      maxLength={40}
                      value={draft.unit}
                      onChange={(e) => update({ unit: e.target.value })}
                    />
                  </label>
                </div>
              </fieldset>
              <fieldset className="cw-plan-mps" disabled={save.isPending}>
                <legend>¿En qué MP se realiza?</legend>
                <div>
                  {mpOptions.map((mp) => (
                    <label key={mp}>
                      <input
                        type="checkbox"
                        checked={draftMps.includes(mp)}
                        onChange={(e) =>
                          update({
                            mps: e.target.checked
                              ? mpOptions.filter(
                                  (option) => option === mp || draftMps.includes(option),
                                )
                              : draftMps.filter((option) => option !== mp),
                          })
                        }
                      />
                      {mp}
                    </label>
                  ))}
                </div>
              </fieldset>
              <div className="cw-inline-actions">
                <button
                  type="button"
                  className="button secondary"
                  disabled={save.isPending}
                  onClick={() => {
                    setAdding(false);
                    setDraft(newDraft());
                    save.reset();
                  }}
                >
                  Cancelar
                </button>
                <button className="button primary" disabled={save.isPending || !draftMps.length}>
                  Guardar e incluir
                </button>
              </div>
            </form>
          ) : (
            <button
              className="button secondary cw-add-exception"
              disabled={save.isPending || !codes.length}
              onClick={() => {
                setDraft({ ...newDraft(), source: slot.activities.length ? 'existing' : 'new' });
                setAdding(true);
                save.reset();
              }}
            >
              <Plus size={17} /> Asociar actividad
            </button>
          )}
        </>
      )}
    </div>
  );
}

function activityValue(activity: Activity) {
  return JSON.stringify([activity.activity, activity.activity_type]);
}
