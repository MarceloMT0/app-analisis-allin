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
    ? controlFromPolicy(row)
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
type QuotaPolicy = ControlledComponentDetail['output_quota_policies'][number];
type UpdateControl = (change: Partial<Control>) => void;

const controlKeys = [
  'policy_type',
  'unit',
  'quota_quantity',
  'window_km',
  'tolerance_percent',
  'minimum_samples',
] as const;

function controlFromPolicy(row: QuotaPolicy): Control {
  return {
    policy_type: row.policy_type,
    unit: row.unit,
    quota_quantity: row.quota_quantity,
    window_km: row.window_km,
    tolerance_percent: row.tolerance_percent,
    minimum_samples: row.minimum_samples,
  };
}

function useConsumptionControl(
  data: ControlledComponentDetail,
  onSaved: (value: ControlledComponentDetail) => void,
) {
  const [draft, setDraft] = useState<Control | null>(null);
  const value = currentControl(data);
  const differs = data.output_quota_policies.some((row) =>
    controlKeys.some((key) => row[key] !== value[key]),
  );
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
  function update(change: Partial<Control>) {
    setDraft((current) => (current ? { ...current, ...change } : null));
  }
  function edit() {
    save.reset();
    setDraft(value);
  }
  return { draft, value, differs, save, update, edit, cancel: () => setDraft(null) };
}

type ControlModel = ReturnType<typeof useConsumptionControl>;

function changeControlType(draft: Control, type: Control['policy_type']) {
  const unit = type === 'liquid' ? (draft.policy_type === 'liquid' ? draft.unit : 'L') : 'UND';
  return { policy_type: type, unit, quota_quantity: draft.quota_quantity ?? 1 };
}

function ConsumptionType({ draft, update }: { draft: Control; update: UpdateControl }) {
  return (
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
              onChange={() => update(changeControlType(draft, type as Control['policy_type']))}
            />
            {label}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

function ControlDistance({
  label,
  value,
  onChange,
}: {
  label: string;
  value: number;
  onChange: (value: number) => void;
}) {
  return (
    <label>
      {label}
      <div className="cw-unit-input">
        <input
          aria-label={label}
          type="number"
          min="1"
          max="10000000"
          step="1"
          required
          value={value}
          onChange={(event) => onChange(Number(event.target.value))}
        />
        <span>km</span>
      </div>
    </label>
  );
}

function LiquidControlFields({ draft, update }: { draft: Control; update: UpdateControl }) {
  return (
    <div className="cw-consumption-fields">
      <ControlDistance
        label="Recorrido evaluado"
        value={draft.window_km}
        onChange={(window_km) => update({ window_km })}
      />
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
            onChange={(event) => update({ tolerance_percent: Number(event.target.value) })}
          />
          <span>%</span>
        </div>
      </label>
    </div>
  );
}

function InstalledQuantity({ draft, update }: { draft: Control; update: UpdateControl }) {
  return (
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
            onChange={(event) =>
              update({ quota_quantity: event.target.value ? Number(event.target.value) : null })
            }
          />
          <span>{draft.unit}</span>
        </div>
      </label>
    </div>
  );
}

function ConsumptionFields({ draft, update }: { draft: Control; update: UpdateControl }) {
  if (draft.policy_type === 'liquid') return <LiquidControlFields draft={draft} update={update} />;
  if (draft.policy_type === 'installed_units')
    return <InstalledQuantity draft={draft} update={update} />;
  return null;
}

function AdvancedConsumption({ draft, update }: { draft: Control; update: UpdateControl }) {
  if (draft.policy_type === 'pieces') return null;
  return (
    <details className="cw-consumption-advanced">
      <summary>Más opciones</summary>
      <div className="cw-consumption-fields">
        <label>
          Unidad
          <input
            required
            maxLength={50}
            value={draft.unit}
            onChange={(event) => update({ unit: event.target.value.toUpperCase() })}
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
              onChange={(event) => update({ minimum_samples: Number(event.target.value) })}
            />
          </label>
        ) : (
          <ControlDistance
            label="Recorrido de respaldo"
            value={draft.window_km}
            onChange={(window_km) => update({ window_km })}
          />
        )}
      </div>
    </details>
  );
}

function ConsumptionForm({ draft, model }: { draft: Control; model: ControlModel }) {
  const { update, save, cancel, differs } = model;
  return (
    <form
      className="cw-consumption-form"
      onSubmit={(event) => {
        event.preventDefault();
        save.mutate();
      }}
    >
      <ConsumptionType draft={draft} update={update} />
      {differs && (
        <p className="cw-caption">Al guardar, este control se aplicará al componente completo.</p>
      )}
      <ConsumptionFields draft={draft} update={update} />
      <AdvancedConsumption draft={draft} update={update} />
      <div className="cw-consumption-preview" aria-live="polite">
        <ControlSummary value={draft} />
      </div>
      {save.error && <ErrorBox error={save.error} />}
      <div className="cw-inline-actions">
        <button className="button primary" disabled={save.isPending}>
          Guardar control
        </button>
        <button type="button" className="text-button" disabled={save.isPending} onClick={cancel}>
          Cancelar
        </button>
      </div>
    </form>
  );
}

function FamilyControls({ policies }: { policies: QuotaPolicy[] }) {
  return (
    <div className="cw-consumption-existing">
      <p className="cw-output-context">Configuraciones distintas por familia.</p>
      {policies.map((row) => (
        <details key={row.family}>
          <summary>{row.family}</summary>
          <ControlSummary value={controlFromPolicy(row)} />
        </details>
      ))}
    </div>
  );
}

function ConsumptionControl({
  data,
  model,
}: {
  data: ControlledComponentDetail;
  model: ControlModel;
}) {
  const { draft, differs, value, edit } = model;
  return (
    <section className="cw-output-rule" aria-labelledby="repeated-rule-title">
      <header className="cw-output-rule-head">
        <h3 id="repeated-rule-title">Salidas repetidas</h3>
        {!draft && canWrite() && (
          <button className="text-button" onClick={edit}>
            <Pencil size={15} aria-hidden="true" /> Editar
          </button>
        )}
      </header>
      {draft ? (
        <ConsumptionForm draft={draft} model={model} />
      ) : differs ? (
        <FamilyControls policies={data.output_quota_policies} />
      ) : (
        <ControlSummary value={value} />
      )}
    </section>
  );
}

type Recent = {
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
};

function recentOutputPath(component: string, calculation: string, site: string[]) {
  const params = new URLSearchParams({ component });
  if (calculation) params.set('calculation_id', calculation);
  for (const value of site) params.append('site', value);
  return '/salidas?' + params;
}

function useConsumptionOutputs(component: string) {
  const [site, setSite] = useState<string[]>([]);
  const [calculation, setCalculation] = useState('');
  const client = useQueryClient();
  const key = ['component-recent-outputs', component, calculation, site];
  const recent = useQuery({
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    queryKey: key,
    queryFn: ({ signal }) =>
      workspaceApi<Recent>(recentOutputPath(component, calculation, site), { signal }),
  });
  useEffect(() => {
    if (!calculation && recent.data?.calculation_id) {
      client.setQueryData(
        ['component-recent-outputs', component, recent.data.calculation_id, site],
        recent.data,
      );
      setCalculation(recent.data.calculation_id);
    }
  }, [calculation, recent.data?.calculation_id]);
  return { recent, site, setSite, calculation };
}

function ConsumptionOutputTable({ rows }: { rows: Recent['items'] }) {
  return (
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
          {rows.map((item, index) => (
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
  );
}

function ConsumptionOutputs({ component }: { component: string }) {
  const { recent, site, setSite, calculation } = useConsumptionOutputs(component);
  const published = calculation || recent.data?.calculation_id || '';
  return (
    <section className="cw-recent" aria-labelledby="recent-component-outputs">
      <header className="cw-recent-heading">
        <h2 id="recent-component-outputs">Últimas salidas</h2>
        <SiteFilter label="Sede" calculation={published} selected={site} onChange={setSite} />
      </header>
      <ConsumptionOutputBody recent={recent} />
    </section>
  );
}

function ConsumptionOutputBody({
  recent,
}: {
  recent: ReturnType<typeof useConsumptionOutputs>['recent'];
}) {
  const rows = recent.data?.items ?? [];
  return (
    <>
      {recent.error && <ErrorBox error={recent.error} retry={() => void recent.refetch()} />}
      <ConsumptionOutputTable rows={rows} />
      {recent.isPending && (
        <p role="status" className="cw-caption">
          Consultando salidas…
        </p>
      )}
      {recent.isSuccess && !rows.length && <Empty title="Sin salidas registradas" />}
    </>
  );
}

export function WorkspaceConsumption({
  data,
  onSaved,
}: {
  data: ControlledComponentDetail;
  onSaved: (value: ControlledComponentDetail) => void;
}) {
  const model = useConsumptionControl(data, onSaved);
  return (
    <div className="cw-output-controls">
      <section className="cw-output-rules" aria-labelledby="output-rules-title">
        <h2 id="output-rules-title">Reglas de salida</h2>
        <div className="cw-output-rule-grid">
          <MinimumChange component={data.group.component} system={data.group.system} />
          <ConsumptionControl data={data} model={model} />
        </div>
      </section>
      <ConsumptionOutputs component={data.group.component} />
    </div>
  );
}
