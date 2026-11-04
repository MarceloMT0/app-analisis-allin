import { useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { Info, Pencil } from 'lucide-react';
import { date, number, type ControlledComponentDetail } from './api';
import { workspaceApi } from './componentWorkspaceApi';
import { Empty, ErrorBox } from './ui';
import { MinimumChange } from './MinimumChange';

type Control = {
  policy_type: 'pieces' | 'liquid' | 'installed_units';
  unit: string;
  quota_quantity: number | null;
  window_km: number;
  tolerance_percent: number;
  minimum_samples: number;
};
const labels = { pieces: 'Piezas', installed_units: 'Varias unidades', liquid: 'Líquidos' };
function currentControl(data: ControlledComponentDetail): Control {
  const row = data.output_quota_policies[0];
  return row
    ? {
        policy_type: row.policy_type,
        unit: row.unit,
        quota_quantity: row.quota_quantity,
        window_km: row.window_km,
        tolerance_percent: row.tolerance_percent,
        minimum_samples: row.minimum_samples,
      }
    : {
        policy_type: 'pieces',
        unit: 'UND',
        quota_quantity: 1,
        window_km: 15000,
        tolerance_percent: 20,
        minimum_samples: 10,
      };
}
function ControlSummary({ value }: { value: Control }) {
  return (
    <div className="cw-consumption-rule">
      <span className="cw-caption">
        {value.policy_type === 'pieces'
          ? 'Avisar si vuelve a salir'
          : value.policy_type === 'liquid'
            ? 'Avisar al llegar a'
            : 'Avisar al superar'}
      </span>
      {value.policy_type === 'pieces' ? (
        <div className="cw-pieces-criteria">
          <div>
            <strong>
              20 días <small>o menos</small>
            </strong>
          </div>
          <span className="cw-criteria-or">o</span>
          <div>
            <strong>Antes del 75 %</strong>
            <span className="cw-caption">de su frecuencia de cambio</span>
          </div>
        </div>
      ) : (
        <>
          <strong>
            {value.policy_type === 'liquid' ? (
              <>
                {number(100 + value.tolerance_percent)} % <small>del consumo habitual</small>
              </>
            ) : (
              <>
                {number(value.quota_quantity)} <small>{value.unit} por bus</small>
              </>
            )}
          </strong>
          <div className="cw-tags">
            <span
              className="cw-tag"
              title={
                value.policy_type === 'installed_units'
                  ? `Usa la frecuencia de cada código, o ${number(value.window_km)} km si falta frecuencia.`
                  : undefined
              }
            >
              {value.policy_type === 'liquid'
                ? `Últimos ${number(value.window_km)} km`
                : 'Durante su frecuencia de cambio'}
            </span>
            {value.policy_type === 'liquid' ? (
              <>
                <span className="cw-tag">{value.unit}</span>
                <span
                  className="cw-tag"
                  tabIndex={0}
                  title={`Mediana de al menos ${value.minimum_samples} otros buses de su familia; si no alcanza, se usa la flota. Se conserva la unidad original.`}
                >
                  Referencia automática <Info size={12} />
                </span>
              </>
            ) : (
              <span
                className="cw-tag"
                tabIndex={0}
                title="Dos salidas a 20 días o menos también se señalan para revisión, aunque no superen el cupo."
              >
                Salidas cercanas: 20 días <Info size={12} />
              </span>
            )}
          </div>
        </>
      )}
    </div>
  );
}
export function WorkspaceConsumption({
  data,
  onSaved,
}: {
  data: ControlledComponentDetail;
  onSaved: (value: ControlledComponentDetail) => void;
}) {
  const [draft, setDraft] = useState<Control | null>(null);
  const value = currentControl(data);
  const differs = data.output_quota_policies.some(
    (row) =>
      JSON.stringify({ ...currentControl({ ...data, output_quota_policies: [row] }) }) !==
      JSON.stringify(value),
  );
  const recent = useQuery({
    queryKey: ['component-recent-outputs', data.group.component],
    queryFn: ({ signal }) =>
      workspaceApi<{
        items: {
          date: string;
          code: string;
          padron: string;
          quantity: number;
          unit: string;
          work_order: string;
        }[];
      }>('/salidas?component=' + encodeURIComponent(data.group.component), { signal }),
  });
  const save = useMutation({
    mutationFn: () =>
      workspaceApi<ControlledComponentDetail>('/consumo', {
        method: 'PUT',
        body: JSON.stringify({
          component: data.group.component,
          ...draft,
          expected_versions: Object.fromEntries(
            data.output_quota_policies.map((row) => [row.family, row.version]),
          ),
        }),
      }),
    onSuccess: (next) => {
      setDraft(null);
      onSaved(next);
    },
  });
  const update = (change: Partial<Control>) =>
    setDraft((current) => (current ? { ...current, ...change } : null));
  return (
    <div>
      <MinimumChange component={data.group.component} system={data.group.system} />
      <section className="cw-consumption-card">
        <header className="cw-consumption-head">
          <div>
            <h3>Salidas repetidas</h3>
            <span className="cw-caption">
              {draft
                ? 'Editando'
                : differs
                  ? 'Configuraciones distintas'
                  : labels[value.policy_type]}
            </span>
          </div>
          {!draft && (
            <button
              className="text-button"
              onClick={() => {
                save.reset();
                setDraft(value);
              }}
            >
              <Pencil size={14} />
              Editar
            </button>
          )}
        </header>
        {draft ? (
          <form
            className="cw-consumption-form"
            onSubmit={(e) => {
              e.preventDefault();
              save.mutate();
            }}
          >
            <fieldset className="cw-consumption-type">
              <legend>Tipo de control</legend>
              <div>
                {Object.entries(labels).map(([type, label]) => (
                  <label key={type} className={draft.policy_type === type ? 'selected' : ''}>
                    <input
                      type="radio"
                      name="consumption-type"
                      value={type}
                      checked={draft.policy_type === type}
                      onChange={() =>
                        update({
                          policy_type: type as Control['policy_type'],
                          unit:
                            type === 'liquid'
                              ? draft.policy_type === 'liquid'
                                ? draft.unit
                                : 'L'
                              : 'UND',
                          quota_quantity: draft.quota_quantity ?? 1,
                        })
                      }
                    />
                    {label}
                  </label>
                ))}
              </div>
            </fieldset>
            {differs && (
              <p className="cw-caption">
                Al guardar, este control se aplicará al componente completo.
              </p>
            )}
            {draft.policy_type === 'liquid' ? (
              <div className="cw-consumption-fields">
                <label>
                  Recorrido evaluado
                  <div className="cw-unit-input">
                    <input
                      aria-label="Recorrido evaluado"
                      type="number"
                      min="1"
                      max="10000000"
                      step="1"
                      required
                      value={draft.window_km}
                      onChange={(e) => update({ window_km: Number(e.target.value) })}
                    />
                    <span>km</span>
                  </div>
                </label>
                <label>
                  Margen sobre lo habitual
                  <div className="cw-unit-input">
                    <input
                      aria-label="Margen sobre lo habitual"
                      type="number"
                      min="0"
                      max="1000"
                      step="0.1"
                      required
                      value={draft.tolerance_percent}
                      onChange={(e) => update({ tolerance_percent: Number(e.target.value) })}
                    />
                    <span>%</span>
                  </div>
                </label>
              </div>
            ) : draft.policy_type === 'installed_units' ? (
              <div className="cw-consumption-fields">
                <label>
                  Cantidad instalada por bus
                  <div className="cw-unit-input">
                    <input
                      type="number"
                      min="0.01"
                      max="1000000"
                      step="0.01"
                      required
                      value={draft.quota_quantity ?? ''}
                      onChange={(e) =>
                        update({ quota_quantity: e.target.value ? Number(e.target.value) : null })
                      }
                    />
                    <span>{draft.unit}</span>
                  </div>
                </label>
              </div>
            ) : null}
            {draft.policy_type !== 'pieces' && (
              <details className="cw-consumption-advanced">
                <summary>Más opciones</summary>
                <div className="cw-consumption-fields">
                  <label>
                    Unidad
                    <input
                      required
                      maxLength={50}
                      value={draft.unit}
                      onChange={(e) => update({ unit: e.target.value.toUpperCase() })}
                      list="cw-consumption-units"
                    />
                    <datalist id="cw-consumption-units">
                      {['L', 'GL', 'GLN', 'UND'].map((unit) => (
                        <option key={unit} value={unit} />
                      ))}
                    </datalist>
                  </label>
                  {draft.policy_type === 'liquid' ? (
                    <label>
                      Otros buses de referencia
                      <input
                        type="number"
                        min="3"
                        max="10000"
                        step="1"
                        required
                        value={draft.minimum_samples}
                        onChange={(e) => update({ minimum_samples: Number(e.target.value) })}
                      />
                    </label>
                  ) : (
                    <label>
                      Recorrido de respaldo
                      <div className="cw-unit-input">
                        <input
                          type="number"
                          min="1"
                          max="10000000"
                          step="1"
                          required
                          value={draft.window_km}
                          onChange={(e) => update({ window_km: Number(e.target.value) })}
                        />
                        <span>km</span>
                      </div>
                    </label>
                  )}
                </div>
              </details>
            )}
            <div className="cw-consumption-preview" aria-live="polite">
              <ControlSummary value={draft} />
            </div>
            {save.error && <ErrorBox error={save.error} />}
            <div className="cw-inline-actions">
              <button className="button primary" disabled={save.isPending}>
                Guardar control
              </button>
              <button
                type="button"
                className="text-button"
                disabled={save.isPending}
                onClick={() => setDraft(null)}
              >
                Cancelar
              </button>
            </div>
          </form>
        ) : differs ? (
          <div className="cw-consumption-existing">
            {data.output_quota_policies.map((row) => (
              <details key={row.family}>
                <summary>{row.family}</summary>
                <ControlSummary value={currentControl({ ...data, output_quota_policies: [row] })} />
              </details>
            ))}
          </div>
        ) : (
          <ControlSummary value={value} />
        )}
      </section>
      <section className="cw-recent">
        <div className="cw-section-heading">
          <h3>Últimas salidas</h3>
        </div>
        {recent.error && <ErrorBox error={recent.error} retry={() => void recent.refetch()} />}
        <div className="cw-table-scroll">
          <table>
            <thead>
              <tr>
                <th>Fecha</th>
                <th>Código</th>
                <th>Padrón</th>
                <th>Cantidad</th>
              </tr>
            </thead>
            <tbody>
              {recent.data?.items.map((item, index) => (
                <tr key={`${item.date}:${item.code}:${item.padron}:${item.work_order}:${index}`}>
                  <td>{date(item.date)}</td>
                  <td>{item.code}</td>
                  <td>{item.padron}</td>
                  <td>
                    {number(item.quantity)} {item.unit}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {recent.isSuccess && !recent.data.items.length && <Empty title="Sin salidas registradas" />}
      </section>
    </div>
  );
}
