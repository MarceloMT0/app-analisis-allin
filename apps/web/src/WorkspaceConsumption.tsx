import { kilometers } from './distanceFormat';
import { SiteFilter, SiteLabels } from './SiteFilter';
import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Info, Pencil } from 'lucide-react';
import { date, number, type ControlledComponentDetail } from './api';
import { workspaceApi } from './componentWorkspaceApi';
import { Empty, ErrorBox } from './ui';
import { canWrite } from './session';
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
  if (value.policy_type === 'pieces')
    return (
      <div className="cw-consumption-rule">
        <strong className="cw-output-value">
          20 días <small>o menos</small>
        </strong>
        <p className="cw-output-context">O antes del 75 % de su frecuencia de cambio.</p>
      </div>
    );
  if (value.policy_type === 'liquid')
    return (
      <div className="cw-consumption-rule">
        <strong className="cw-output-value">
          {number(100 + value.tolerance_percent)} % <small>del consumo habitual</small>
        </strong>
        <p className="cw-output-context">
          Últimos {kilometers(value.window_km)} km · {value.unit} ·{' '}
          <span
            className="cw-reference-note"
            tabIndex={0}
            title={`Mediana de al menos ${value.minimum_samples} otros buses de su familia. Si no alcanza, se usa la flota.`}
          >
            Referencia automática <Info size={13} aria-hidden="true" />
          </span>
        </p>
      </div>
    );
  return (
    <div className="cw-consumption-rule">
      <strong className="cw-output-value">
        {number(value.quota_quantity)} <small>{value.unit} por bus</small>
      </strong>
      <p
        className="cw-output-context"
        title={`Usa la frecuencia de cada código, o ${kilometers(value.window_km)} km si falta frecuencia.`}
      >
        Durante su frecuencia de cambio. Salidas a 20 días o menos se señalan para revisión.
      </p>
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
  const [site, setSite] = useState<string[]>([]);
  const [calculation, setCalculation] = useState('');
  const client = useQueryClient();
  const recent = useQuery({
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    queryKey: ['component-recent-outputs', data.group.component, calculation, site],
    queryFn: ({ signal }) =>
      workspaceApi<{
        calculation_id: string;
        items: {
          sites?: string[];
          date: string;
          code: string;
          padron: string;
          quantity: number;
          unit: string;
          work_order: string;
        }[];
      }>(
        '/salidas?' +
          new URLSearchParams([
            ['component', data.group.component],
            ...(calculation ? [['calculation_id', calculation]] : []),
            ...site.map((s) => ['site', s]),
          ]),
        { signal },
      ),
  });
  useEffect(() => {
    if (!calculation && recent.data?.calculation_id) {
      client.setQueryData(
        ['component-recent-outputs', data.group.component, recent.data.calculation_id, site],
        recent.data,
      );
      setCalculation(recent.data.calculation_id);
    }
  }, [calculation, recent.data?.calculation_id]);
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
    <div className="cw-output-controls">
      <section className="cw-output-rules" aria-labelledby="output-rules-title">
        <h2 id="output-rules-title">Reglas de salida</h2>
        <div className="cw-output-rule-grid">
          <MinimumChange component={data.group.component} system={data.group.system} />
          <section className="cw-output-rule" aria-labelledby="repeated-rule-title">
            <header className="cw-output-rule-head">
              <h3 id="repeated-rule-title">Salidas repetidas</h3>
              {!draft && canWrite() && (
                <button
                  className="text-button"
                  onClick={() => {
                    save.reset();
                    setDraft(value);
                  }}
                >
                  <Pencil size={15} aria-hidden="true" />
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
                            update({
                              quota_quantity: e.target.value ? Number(e.target.value) : null,
                            })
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
                <p className="cw-output-context">Configuraciones distintas por familia.</p>
                {data.output_quota_policies.map((row) => (
                  <details key={row.family}>
                    <summary>{row.family}</summary>
                    <ControlSummary
                      value={currentControl({ ...data, output_quota_policies: [row] })}
                    />
                  </details>
                ))}
              </div>
            ) : (
              <ControlSummary value={value} />
            )}
          </section>
        </div>
      </section>
      <section className="cw-recent" aria-labelledby="recent-component-outputs">
        <header className="cw-recent-heading">
          <h2 id="recent-component-outputs">Últimas salidas</h2>
          <SiteFilter
            label="Sede"
            calculation={calculation || recent.data?.calculation_id || ''}
            selected={site}
            onChange={setSite}
          />
        </header>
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
                  <td>
                    {date(item.date)}
                    <SiteLabels sites={item.sites} />
                  </td>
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
        {recent.isPending && (
          <p role="status" className="cw-caption">
            Consultando salidas…
          </p>
        )}
        {recent.isSuccess && !recent.data.items.length && <Empty title="Sin salidas registradas" />}
      </section>
    </div>
  );
}
