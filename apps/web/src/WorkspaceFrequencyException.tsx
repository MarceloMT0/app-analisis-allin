import { kilometers } from './distanceFormat';
import { useMemo, useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { Plus, X } from 'lucide-react';
import { ErrorBox, Modal } from './ui';
import type { ComponentVariant, TechnicalCatalog, TechnicalCondition } from './technicalApi';
import { workspaceApi, type FrequencyException, type WorkspaceData } from './componentWorkspaceApi';
import { MultiSelectFilter } from './MultiSelectFilter';

export function frequencyConditions(conditions: TechnicalCondition[], catalog?: TechnicalCatalog) {
  return conditions
    .map((c) => {
      const label =
        catalog?.attributes.find((a) => a.key === c.attribute)?.label ??
        (c.attribute === 'padron' ? 'Padrón' : c.attribute);
      return (
        label +
        ': ' +
        c.values.map((id) => catalog?.values.find((v) => v.id === id)?.label ?? id).join(' o ')
      );
    })
    .join(' · ');
}

function frequencyExceptionId() {
  if (crypto.randomUUID) return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('');
  return [
    hex.slice(0, 8),
    hex.slice(8, 12),
    hex.slice(12, 16),
    hex.slice(16, 20),
    hex.slice(20),
  ].join('-');
}

type ExceptionProps = {
  component: string;
  system: string;
  variant: ComponentVariant | null;
  item: FrequencyException | null;
  rules: FrequencyException[];
  workspace: WorkspaceData;
  catalog: TechnicalCatalog;
  code?: string;
  busy: boolean;
  error: Error | null;
  onClose: () => void;
  onSave: (rules: FrequencyException[]) => Promise<unknown>;
};

type FrequencyPreview = {
  items: { padron: string; km: number | null; origin: string; reason: string }[];
  total: number;
  batch_key: string;
};
const previewPageSize = 25;
const maximumFrequency = 10_000_000;

function exceptionDefault({ item, workspace, variant }: ExceptionProps) {
  return String(
    item?.frequency_km ?? workspace.frequency_results[variant?.id ?? 'component']?.km ?? '',
  );
}

function validException(value: number, conditions: TechnicalCondition[]) {
  return (
    Number.isFinite(value) &&
    value > 0 &&
    value <= maximumFrequency &&
    conditions.every((condition) => condition.values.length)
  );
}

function previewException(props: ExceptionProps, next: FrequencyException[], offset: number) {
  const { component, system, code, variant, workspace } = props;
  return workspaceApi<FrequencyPreview>('/frecuencias/simular', {
    method: 'POST',
    body: JSON.stringify({
      component,
      system,
      action: 'frequency_exceptions',
      scope: variant ? 'variant' : 'component',
      code,
      variant_id: variant?.id,
      variant_expected_version: variant?.version,
      expected_version: workspace.settings.version,
      frequency_exceptions: next,
      offset,
      limit: previewPageSize,
    }),
  });
}

function useExceptionDraft(props: ExceptionProps) {
  const { item, rules, workspace, variant } = props;
  const [id] = useState(() => item?.id ?? frequencyExceptionId());
  const [conditions, setConditions] = useState<TechnicalCondition[]>(
    item?.conditions ?? [{ attribute: 'gearbox_make', values: [] }],
  );
  const [km, setKm] = useState(() => exceptionDefault(props));
  const [offset, setOffset] = useState(0);
  const value = Number(km);
  const next = [...rules.filter((rule) => rule.id !== id), { id, conditions, frequency_km: value }];
  const valid = validException(value, conditions);
  const signature = JSON.stringify([next, workspace.settings.version, variant?.version]);
  const preview = useMutation({
    mutationFn: ({ pageOffset }: { pageOffset: number; signature: string }) =>
      previewException(props, next, pageOffset),
    retry: false,
  });

  function changed() {
    preview.reset();
    setOffset(0);
  }
  function updateConditions(nextConditions: TechnicalCondition[]) {
    setConditions(nextConditions);
    changed();
  }
  function updateKm(value: string) {
    setKm(value);
    changed();
  }
  function show(pageOffset: number) {
    setOffset(pageOffset);
    preview.mutate({ pageOffset, signature });
  }
  function updateCondition(index: number, condition: TechnicalCondition) {
    updateConditions(conditions.map((old, i) => (i === index ? condition : old)));
  }
  return {
    conditions,
    km,
    offset,
    next,
    valid,
    signature,
    preview,
    show,
    updateKm,
    updateConditions,
    updateCondition,
  };
}

type ExceptionModel = ReturnType<typeof useExceptionDraft>;

type Attribute = TechnicalCatalog['attributes'][number];
type ValueOption = { value: string; label: string };

function frequencyAttributes(catalog: TechnicalCatalog): Attribute[] {
  return [
    ...catalog.attributes.filter(({ key }) => key !== 'family' && key !== 'padron'),
    { key: 'padron', label: 'Padrón' },
  ];
}

function valuesByAttribute(catalog: TechnicalCatalog) {
  const values = new Map<string, ValueOption[]>();
  for (const value of catalog.values) {
    const options = values.get(value.attribute);
    const item = { value: value.id, label: value.label };
    if (options) options.push(item);
    else values.set(value.attribute, [item]);
  }
  return values;
}

function conditionPadrons(value: string) {
  return value
    .split(',')
    .map((item) => item.trim())
    .filter(Boolean);
}

function ExceptionConditionValues({
  condition,
  label,
  options,
  update,
}: {
  condition: TechnicalCondition;
  label: string;
  options: ValueOption[];
  update: (values: string[]) => void;
}) {
  if (condition.attribute === 'padron') {
    return (
      <label>
        Es
        <input
          aria-label={label}
          value={condition.values.join(', ')}
          placeholder="2001, 2002"
          onChange={(event) => update(conditionPadrons(event.target.value))}
        />
      </label>
    );
  }
  return (
    <MultiSelectFilter
      label="Es"
      ariaLabel={label}
      emptyLabel="Seleccionar…"
      options={options}
      selected={condition.values}
      onChange={update}
    />
  );
}

function ExceptionCondition({
  condition,
  index,
  attributes,
  conditions,
  options,
  busy,
  update,
  remove,
}: {
  condition: TechnicalCondition;
  index: number;
  attributes: Attribute[];
  conditions: TechnicalCondition[];
  options: ValueOption[];
  busy: boolean;
  update: (value: TechnicalCondition) => void;
  remove: () => void;
}) {
  return (
    <div className="cw-exception-condition">
      <label>
        {index ? 'Y' : 'Cuando'}
        <select
          aria-label={'Característica ' + (index + 1)}
          value={condition.attribute}
          onChange={(event) => update({ attribute: event.target.value, values: [] })}
        >
          {attributes.map(({ key, label }) => (
            <option
              key={key}
              value={key}
              disabled={
                key !== condition.attribute && conditions.some((item) => item.attribute === key)
              }
            >
              {label}
            </option>
          ))}
        </select>
      </label>
      <ExceptionConditionValues
        condition={condition}
        label={'Valores ' + (index + 1)}
        options={options}
        update={(values) => update({ ...condition, values })}
      />
      <button
        type="button"
        className="icon-button"
        disabled={conditions.length === 1 || busy}
        aria-label={'Quitar condición ' + (index + 1)}
        onClick={remove}
      >
        <X size={16} />
      </button>
    </div>
  );
}

function ExceptionConditions({
  catalog,
  model,
  busy,
}: {
  catalog: TechnicalCatalog;
  model: ExceptionModel;
  busy: boolean;
}) {
  const { conditions, updateConditions, updateCondition } = model;
  const attributes = useMemo(() => frequencyAttributes(catalog), [catalog]);
  const values = useMemo(() => valuesByAttribute(catalog), [catalog]);
  const nextAttribute = attributes.find(
    ({ key }) => !conditions.some((item) => item.attribute === key),
  );
  function add() {
    if (nextAttribute)
      updateConditions([...conditions, { attribute: nextAttribute.key, values: [] }]);
  }
  return (
    <>
      {conditions.map((condition, index) => (
        <ExceptionCondition
          key={index}
          condition={condition}
          index={index}
          attributes={attributes}
          conditions={conditions}
          options={values.get(condition.attribute) || []}
          busy={busy}
          update={(value) => updateCondition(index, value)}
          remove={() => updateConditions(conditions.filter((_, i) => i !== index))}
        />
      ))}
      <button
        type="button"
        className="text-button"
        disabled={conditions.length >= 15 || busy || !nextAttribute}
        onClick={add}
      >
        <Plus size={15} /> Añadir condición
      </button>
    </>
  );
}

function ExceptionDistance({ km, update }: { km: string; update: (value: string) => void }) {
  return (
    <label className="cw-exception-distance">
      Cambiar cada
      <div className="cw-unit-input">
        <input
          aria-label="Frecuencia de la excepción"
          type="number"
          value={km}
          min="1"
          max={maximumFrequency}
          step="any"
          required
          onChange={(event) => update(event.target.value)}
        />
        <span>km</span>
      </div>
    </label>
  );
}

const originLabels = new Map([
  ['exception', 'Excepción'],
  ['variant', 'Variante'],
  ['component', 'General'],
]);

function FrequencyPreviewRow({ row }: { row: FrequencyPreview['items'][number] }) {
  return (
    <div>
      <strong>{row.padron}</strong>
      <span>{row.km != null ? kilometers(row.km) + ' km' : row.reason || 'Sin definir'}</span>
      <small>{originLabels.get(row.origin) || ''}</small>
    </div>
  );
}

function FrequencyPreviewPager({ data, model }: { data: FrequencyPreview; model: ExceptionModel }) {
  const { offset, preview, show } = model;
  const end = offset + previewPageSize;
  return (
    <div className="cw-preview-pages">
      <button
        type="button"
        className="text-button"
        disabled={!offset || preview.isPending}
        onClick={() => show(offset - previewPageSize)}
      >
        Anterior
      </button>
      <small>
        {data.total ? offset + 1 : 0}–{Math.min(end, data.total)} de {data.total}
      </small>
      <button
        type="button"
        className="text-button"
        disabled={end >= data.total || preview.isPending}
        onClick={() => show(end)}
      >
        Siguiente
      </button>
    </div>
  );
}

function ExceptionPreview({ model, busy }: { model: ExceptionModel; busy: boolean }) {
  const { preview, offset, valid, signature, show } = model;
  const current = preview.variables?.signature === signature ? preview.data : undefined;
  return (
    <details className="cw-exception-preview">
      <summary>Vista previa por vehículo</summary>
      <button
        type="button"
        className="button secondary"
        disabled={!valid || preview.isPending || busy}
        onClick={() => show(offset)}
      >
        {preview.isPending ? 'Calculando…' : 'Ver frecuencia'}
      </button>
      {preview.error && <ErrorBox error={preview.error} />}
      {current && (
        <>
          <div className="cw-exception-results">
            {current.items.map((row) => (
              <FrequencyPreviewRow key={row.padron} row={row} />
            ))}
          </div>
          <FrequencyPreviewPager data={current} model={model} />
        </>
      )}
    </details>
  );
}

function ExceptionForm({ props, model }: { props: ExceptionProps; model: ExceptionModel }) {
  const { onSave, onClose, error, code, busy, catalog } = props;
  const blocked = !model.valid || busy;
  return (
    <form
      className="cw-exception-form"
      onSubmit={async (event) => {
        event.preventDefault();
        if (blocked) return;
        try {
          await onSave(model.next);
          onClose();
        } catch {
          /* retain draft */
        }
      }}
    >
      <ExceptionConditions catalog={catalog} model={model} busy={busy} />
      <ExceptionDistance km={model.km} update={model.updateKm} />
      {code && <ExceptionPreview model={model} busy={busy} />}
      {error && <ErrorBox error={error} />}
      <div className="cw-exception-actions">
        <button type="button" className="button secondary" disabled={busy} onClick={onClose}>
          Cancelar
        </button>
        <button className="button primary" disabled={blocked}>
          Guardar excepción
        </button>
      </div>
    </form>
  );
}

export function WorkspaceFrequencyException(props: ExceptionProps) {
  const { item, variant, onClose, busy } = props;
  const model = useExceptionDraft(props);
  return (
    <Modal
      title={item ? 'Editar excepción' : 'Nueva excepción'}
      description={variant?.name ?? 'Frecuencia general'}
      open
      onClose={onClose}
      busy={busy}
    >
      <ExceptionForm props={props} model={model} />
    </Modal>
  );
}
