import { kilometers } from './distanceFormat';
import { useState } from 'react';
import { Pencil, Plus } from 'lucide-react';
import type { ControlledComponentDetail } from './api';
import { ErrorBox, Modal } from './ui';
import type { CompatibilityPolicy, ComponentVariant, TechnicalCatalog } from './technicalApi';
import type { FrequencyException, WorkspaceData, WorkspacePatch } from './componentWorkspaceApi';
import { WorkspaceMenu } from './WorkspaceMenu';
import { WorkspaceFrequencyException, frequencyConditions } from './WorkspaceFrequencyException';

type FrequenciesProps = {
  data: ControlledComponentDetail;
  system: string;
  workspace: WorkspaceData;
  variants: ComponentVariant[];
  policies: CompatibilityPolicy[];
  catalog?: TechnicalCatalog;
  onPatch: (change: WorkspacePatch) => Promise<unknown>;
  busy: boolean;
  error: Error | null;
  initialCode?: string;
  onEdited: () => void;
  active?: boolean;
};

type FrequencyScope = 'component' | 'variant';
type FrequencyEditing = { scope: FrequencyScope; id: string; value: string };
type ExceptionEditor = { variant: ComponentVariant | null; item: FrequencyException | null };
type ExceptionRemoval = { variant: ComponentVariant | null; item: FrequencyException };
type CodeEdit = { codes: string[]; value: string };

function initialFrequency({
  initialCode,
  policies,
  workspace,
}: FrequenciesProps): FrequencyEditing | null {
  if (!initialCode) return null;
  const variant = policies.find(
    (item) => item.code === initialCode && !item.association_conflict,
  )?.variant_id;
  const id = variant ?? 'component';
  return {
    scope: variant ? 'variant' : 'component',
    id,
    value: String(workspace.frequency_results[id]?.km ?? ''),
  };
}

function frequencyRules(workspace: WorkspaceData, variant: ComponentVariant | null) {
  return workspace.settings.frequency_exceptions?.[variant?.id ?? 'component'] ?? [];
}

function useFrequencyActions(props: FrequenciesProps) {
  const { workspace, variants, onPatch } = props;
  const [editing, setEditing] = useState(() => initialFrequency(props));
  const [exception, setException] = useState<ExceptionEditor | null>(null);
  const [deleting, setDeleting] = useState<ExceptionRemoval | null>(null);
  const [codeEdit, setCodeEdit] = useState<CodeEdit | null>(null);
  const rules = (variant: ComponentVariant | null) => frequencyRules(workspace, variant);
  const patch = (scope: FrequencyScope, id: string, km: number | null) =>
    onPatch({
      action: 'frequency',
      scope,
      frequency_km: km,
      ...(scope === 'variant'
        ? {
            variant_id: id,
            variant_expected_version: variants.find((variant) => variant.id === id)?.version,
          }
        : {}),
    });
  const saveExceptions = (variant: ComponentVariant | null, items: FrequencyException[]) =>
    onPatch({
      action: 'frequency_exceptions',
      scope: variant ? 'variant' : 'component',
      variant_id: variant?.id,
      variant_expected_version: variant?.version,
      frequency_exceptions: items,
    });
  return {
    editing,
    setEditing,
    exception,
    setException,
    deleting,
    setDeleting,
    codeEdit,
    setCodeEdit,
    rules,
    patch,
    saveExceptions,
  };
}

type FrequencyActions = ReturnType<typeof useFrequencyActions>;

function FrequencyInlineForm({
  edit,
  label,
  busy,
  model,
}: {
  edit: FrequencyEditing;
  label: string;
  busy: boolean;
  model: FrequencyActions;
}) {
  const { scope, id, value } = edit;
  async function save() {
    try {
      await model.patch(scope, id, Number(value));
      model.setEditing(null);
    } catch {
      /* retain draft */
    }
  }
  return (
    <form
      className="cw-frequency-edit"
      onSubmit={(event) => {
        event.preventDefault();
        void save();
      }}
    >
      <label>
        Cambio cada
        <div className="cw-unit-input">
          <input
            autoFocus
            type="number"
            aria-label={'Frecuencia en km de ' + label}
            value={value}
            min="1"
            max="10000000"
            step="any"
            required
            onChange={(event) => model.setEditing({ ...edit, value: event.target.value })}
          />
          <span>km</span>
        </div>
      </label>
      <div className="cw-inline-actions">
        <button className="button primary" disabled={busy}>
          Guardar
        </button>
        <button
          type="button"
          className="text-button"
          disabled={busy}
          onClick={() => model.setEditing(null)}
        >
          Cancelar
        </button>
      </div>
    </form>
  );
}

function FrequencyValue({
  scope,
  id,
  label,
  props,
  model,
}: {
  scope: FrequencyScope;
  id: string;
  label: string;
  props: FrequenciesProps;
  model: FrequencyActions;
}) {
  const { workspace, busy, onEdited } = props;
  const { editing, setEditing } = model;
  if (editing?.scope === scope && editing.id === id) {
    return <FrequencyInlineForm edit={editing} label={label} busy={busy} model={model} />;
  }
  const km = workspace.frequency_results[id]?.km;
  function edit() {
    setEditing({ scope, id, value: String(km ?? '') });
    onEdited();
  }
  return (
    <div className="cw-frequency-value">
      <strong>{km != null ? kilometers(km) + ' km' : 'Sin frecuencia definida'}</strong>
      <button
        className="text-button"
        disabled={busy}
        aria-label={'Editar frecuencia de ' + label}
        onClick={edit}
      >
        <Pencil size={17} /> Editar
      </button>
    </div>
  );
}

function FrequencyExceptionRow({
  item,
  variant,
  props,
  model,
}: {
  item: FrequencyException;
  variant: ComponentVariant | null;
  props: FrequenciesProps;
  model: FrequencyActions;
}) {
  const { busy, catalog } = props;
  const conditions = frequencyConditions(item.conditions, catalog);
  return (
    <article className="cw-frequency-exception">
      <div>
        <small>Si</small>
        <strong>{conditions}</strong>
      </div>
      <strong>{kilometers(item.frequency_km)} km</strong>
      <button
        className="text-button"
        disabled={busy || !catalog}
        aria-label={'Editar excepción ' + conditions}
        onClick={() => model.setException({ variant, item })}
      >
        Editar
      </button>
      <WorkspaceMenu label={'Opciones de excepción ' + conditions}>
        <button disabled={busy} onClick={() => model.setDeleting({ variant, item })}>
          Eliminar excepción
        </button>
      </WorkspaceMenu>
    </article>
  );
}

function FrequencyExceptions({
  variant,
  props,
  model,
}: {
  variant: ComponentVariant | null;
  props: FrequenciesProps;
  model: FrequencyActions;
}) {
  const items = model.rules(variant);
  const label = variant?.name ?? 'Frecuencia general';
  return (
    <>
      {items.length > 0 && (
        <div className="cw-frequency-exceptions">
          <h4>Excepciones</h4>
          {items.map((item) => (
            <FrequencyExceptionRow
              key={item.id}
              item={item}
              variant={variant}
              props={props}
              model={model}
            />
          ))}
        </div>
      )}
      <button
        className="button secondary cw-add-exception"
        disabled={props.busy || !props.catalog}
        onClick={() => model.setException({ variant, item: null })}
        aria-label={'Añadir excepción a ' + label}
      >
        <Plus size={17} /> Añadir excepción
      </button>
    </>
  );
}

const inheritingOrigins = new Set(['component', 'existing', 'undefined']);

function componentPreviewCode(
  data: ControlledComponentDetail,
  system: string,
  workspace: WorkspaceData,
) {
  return data.codes.find(({ item }) => {
    const origin = workspace.frequency_results[item.code]?.origin;
    return item.effective_system === system && origin != null && inheritingOrigins.has(origin);
  })?.item.code;
}

function previewCode(props: FrequenciesProps, variant: ComponentVariant | null) {
  if (variant)
    return props.policies.find(
      (policy) => policy.variant_id === variant.id && !policy.association_conflict,
    )?.code;
  return componentPreviewCode(props.data, props.system, props.workspace);
}

function VariantFrequency({
  variant,
  props,
  model,
}: {
  variant: ComponentVariant;
  props: FrequenciesProps;
  model: FrequencyActions;
}) {
  const own = Object.hasOwn(props.workspace.settings.variant_frequencies, variant.id);
  return (
    <section className="cw-frequency-variant" aria-label={'Frecuencia de ' + variant.name}>
      <header>
        <div>
          <h3>{variant.name}</h3>
          <small className="cw-caption">
            {own ? 'Frecuencia de la variante' : 'Usa la frecuencia general'}
          </small>
        </div>
        <FrequencyValue
          scope="variant"
          id={variant.id}
          label={variant.name}
          props={props}
          model={model}
        />
      </header>
      {own && (
        <div className="cw-frequency-inherit">
          <button
            className="text-button"
            disabled={props.busy}
            onClick={() => void model.patch('variant', variant.id, null).catch(() => {})}
          >
            Usar general
          </button>
        </div>
      )}
      <FrequencyExceptions variant={variant} props={props} model={model} />
    </section>
  );
}

function LegacyFrequencies({ props, model }: { props: FrequenciesProps; model: FrequencyActions }) {
  const rows = Object.entries(props.workspace.settings.code_frequencies);
  if (!rows.length) return null;
  return (
    <details className="cw-legacy-frequencies">
      <summary>Excepciones por código ({rows.length})</summary>
      {rows.map(([code, km]) => (
        <div key={code}>
          <strong>{code}</strong>
          <span>{kilometers(km)} km</span>
          <button
            className="text-button"
            disabled={props.busy}
            onClick={() => model.setCodeEdit({ codes: [code], value: String(km) })}
          >
            Editar
          </button>
          <button
            className="text-button"
            disabled={props.busy}
            onClick={() =>
              void props
                .onPatch({ action: 'frequency', scope: 'code', code, frequency_km: null })
                .catch(() => {})
            }
          >
            Usar frecuencia heredada
          </button>
        </div>
      ))}
    </details>
  );
}

function CodeFrequencyDialog({
  edit,
  props,
  model,
}: {
  edit: CodeEdit;
  props: FrequenciesProps;
  model: FrequencyActions;
}) {
  const { busy, error, onPatch } = props;
  const close = () => model.setCodeEdit(null);
  async function save() {
    try {
      await onPatch({
        action: 'frequency',
        scope: 'code',
        code: edit.codes[0],
        codes: edit.codes,
        frequency_km: Number(edit.value),
      });
      close();
    } catch {
      /* retain draft */
    }
  }
  return (
    <Modal
      open
      title="Editar frecuencia del código"
      description={edit.codes.join(' · ')}
      onClose={close}
      busy={busy}
    >
      <form
        className="form"
        onSubmit={(event) => {
          event.preventDefault();
          void save();
        }}
      >
        {error && <ErrorBox error={error} />}
        <label>
          Frecuencia en km
          <input
            type="number"
            required
            min="1"
            max="10000000"
            step="any"
            value={edit.value}
            onChange={(event) => model.setCodeEdit({ ...edit, value: event.target.value })}
          />
        </label>
        <button className="button primary" disabled={busy}>
          Guardar
        </button>
      </form>
    </Modal>
  );
}

function FrequencyRemovalDialog({
  removal,
  props,
  model,
}: {
  removal: ExceptionRemoval;
  props: FrequenciesProps;
  model: FrequencyActions;
}) {
  const { item, variant } = removal;
  const { catalog, error, busy } = props;
  const close = () => model.setDeleting(null);
  async function remove() {
    try {
      await model.saveExceptions(
        variant,
        model.rules(variant).filter((rule) => rule.id !== item.id),
      );
      close();
    } catch {
      /* retain dialog */
    }
  }
  return (
    <Modal
      title="Eliminar excepción"
      description={frequencyConditions(item.conditions, catalog)}
      open
      onClose={close}
      busy={busy}
    >
      <p>Se volverá a evaluar la frecuencia aplicable a cada bus.</p>
      {error && <ErrorBox error={error} />}
      <div className="cw-exception-actions">
        <button className="button secondary" disabled={busy} onClick={close}>
          Cancelar
        </button>
        <button className="button primary" disabled={busy} onClick={() => void remove()}>
          Eliminar excepción
        </button>
      </div>
    </Modal>
  );
}

function FrequencyEditorDialogs({
  props,
  model,
}: {
  props: FrequenciesProps;
  model: FrequencyActions;
}) {
  const { codeEdit, exception, deleting } = model;
  const { catalog, data, system, workspace, busy, error } = props;
  return (
    <>
      {codeEdit && <CodeFrequencyDialog edit={codeEdit} props={props} model={model} />}
      {exception && catalog && (
        <WorkspaceFrequencyException
          component={data.group.component}
          system={exception.variant?.system ?? system}
          variant={exception.variant}
          item={exception.item}
          rules={model.rules(exception.variant)}
          workspace={workspace}
          catalog={catalog}
          code={previewCode(props, exception.variant)}
          busy={busy}
          error={error}
          onClose={() => model.setException(null)}
          onSave={(items) => model.saveExceptions(exception.variant, items)}
        />
      )}
      {deleting && <FrequencyRemovalDialog removal={deleting} props={props} model={model} />}
    </>
  );
}

export function WorkspaceFrequencies(props: FrequenciesProps) {
  const { active = true, error, data, variants } = props;
  const model = useFrequencyActions(props);
  if (!active) return null;
  return (
    <div className="cw-frequencies cw-frequency-hierarchy">
      {error && <ErrorBox error={error} />}
      <section
        className="cw-frequency-container"
        aria-label={'Frecuencias de ' + data.group.component}
      >
        <header className="cw-frequency-general">
          <h3>Frecuencia general</h3>
          <FrequencyValue
            scope="component"
            id="component"
            label="Frecuencia general"
            props={props}
            model={model}
          />
          <FrequencyExceptions variant={null} props={props} model={model} />
        </header>
        <div className="cw-frequency-variants">
          {variants.map((variant) => (
            <VariantFrequency key={variant.id} variant={variant} props={props} model={model} />
          ))}
        </div>
      </section>
      <LegacyFrequencies props={props} model={model} />
      <FrequencyEditorDialogs props={props} model={model} />
    </div>
  );
}
