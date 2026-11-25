import { useState, type ReactNode } from 'react';
import type { ControlledComponentDetail, IndependentComponentPolicy } from './api';
import { ErrorBox, Modal } from './ui';
import type { ComponentVariant } from './technicalApi';

export type Editor = 'name' | 'add' | 'families';

type PolicyWrite = Omit<IndependentComponentPolicy, 'reason' | 'version'> & {
  expected_version: number | null;
};
export type Change = {
  expected_batch_key?: string;
  classification_versions?: Record<string, number | null>;
  require_unclassified_codes?: string[];
  component?: string;
  system?: string;
  codes?: string[];
  independent_policy?: PolicyWrite;
  variant_assignments?: {
    code: string;
    variant_id: string;
    variant_expected_version: number;
    expected_version: number | null;
  }[];
};

function policyWrite(value: IndependentComponentPolicy): PolicyWrite {
  const { reason: _reason, version, ...rest } = value;
  return { ...rest, expected_version: version };
}
type EditorProps = {
  editor: Editor;
  data: ControlledComponentDetail;
  systems: string[];
  variants: ComponentVariant[];
  busy: boolean;
  error: Error | null;
  onClose: () => void;
  onSave: (value: Change) => void;
};
type EditorFormProps = Pick<EditorProps, 'busy' | 'error' | 'onClose'>;

function WorkspaceEditForm({
  busy,
  error,
  onClose,
  onSubmit,
  children,
}: EditorFormProps & { onSubmit: () => string | void; children: ReactNode }) {
  const [localError, setLocalError] = useState('');
  return (
    <form
      className="cw-form"
      onSubmit={(event) => {
        event.preventDefault();
        setLocalError(onSubmit() || '');
      }}
    >
      {children}
      {localError && (
        <p className="field-error" role="alert">
          {localError}
        </p>
      )}
      {error && <ErrorBox error={error} />}
      <div className="cw-save-bar">
        <button className="button secondary" type="button" disabled={busy} onClick={onClose}>
          Cancelar
        </button>
        <button className="button primary" disabled={busy}>
          {busy ? 'Guardando…' : 'Guardar'}
        </button>
      </div>
    </form>
  );
}

function initialSystem(group: ControlledComponentDetail['group']) {
  return group.system || (group.systems.length === 1 ? group.systems[0] : '');
}

function WorkspaceNameForm(props: EditorProps) {
  const { data, systems, onSave } = props;
  const [name, setName] = useState(data.group.component);
  const [system, setSystem] = useState(() => initialSystem(data.group));
  function submit() {
    const component = name.trim().toUpperCase();
    const nextSystem = system.trim().toUpperCase();
    if (!component || !nextSystem) return 'Completa nombre y sistema.';
    onSave({ component, system: nextSystem });
  }
  return (
    <WorkspaceEditForm {...props} onSubmit={submit}>
      <div className="cw-fields">
        <label>
          Nombre <input required value={name} onChange={(event) => setName(event.target.value)} />
        </label>
        <label>
          Sistema
          <input
            required
            aria-label="Sistema"
            list="cw-systems"
            value={system}
            onChange={(event) => setSystem(event.target.value)}
          />
          <datalist id="cw-systems">
            {systems.map((value) => (
              <option key={value}>{value}</option>
            ))}
          </datalist>
        </label>
      </div>
    </WorkspaceEditForm>
  );
}

function addition(
  code: string,
  data: ControlledComponentDetail,
  variant?: ComponentVariant,
): Change {
  const next: Change = { codes: [...data.group.codes, code].sort() };
  if (variant) {
    next.variant_assignments = [
      {
        code,
        variant_id: variant.id,
        variant_expected_version: variant.version,
        expected_version: null,
      },
    ];
  }
  const policy = data.independent_policy;
  if (policy?.restrict_codes_by_family) {
    next.independent_policy = {
      ...policyWrite(policy),
      code_families: [...policy.code_families, { code, families: data.available_families }],
    };
  }
  return next;
}

function WorkspaceAddForm(props: EditorProps) {
  const { data, variants, onSave } = props;
  const [code, setCode] = useState('');
  const [variantId, setVariantId] = useState('');
  const [system] = useState(() => initialSystem(data.group));
  function submit() {
    const trimmed = code.trim().toUpperCase();
    const next = [...data.group.codes, trimmed];
    if (!trimmed || new Set(next).size !== next.length) return 'Revisa el código.';
    const variant = variants.find((option) => option.id === variantId);
    if (variantId && !variant) return 'La variante ya no está disponible.';
    onSave(addition(trimmed, data, variant));
  }
  return (
    <WorkspaceEditForm {...props} onSubmit={submit}>
      <label>
        Código ERP
        <input
          required
          autoFocus
          value={code}
          onChange={(event) => setCode(event.target.value.toUpperCase())}
        />
      </label>
      <label>
        Variante
        <select value={variantId} onChange={(event) => setVariantId(event.target.value)}>
          <option value="">Sin variante</option>
          {variants
            .filter((variant) => variant.system === system)
            .map((variant) => (
              <option key={variant.id} value={variant.id}>
                {variant.name}
              </option>
            ))}
        </select>
      </label>
    </WorkspaceEditForm>
  );
}

type FamiliesByCode = Record<string, string[]>;

function initialFamilies(data: ControlledComponentDetail) {
  const assigned = new Map(
    data.independent_policy?.code_families.map(({ code, families }) => [code, families]),
  );
  return Object.fromEntries(
    data.group.codes.map((code) => [code, assigned.get(code) ?? data.available_families]),
  );
}

function FamilyCodeOptions({
  code,
  families,
  selected,
  onChange,
}: {
  code: string;
  families: string[];
  selected: string[];
  onChange: (family: string, checked: boolean) => void;
}) {
  return (
    <fieldset className="cw-family-options">
      <legend>{code}</legend>
      {families.map((family) => (
        <label key={family}>
          <input
            type="checkbox"
            checked={selected.includes(family)}
            onChange={(event) => onChange(family, event.target.checked)}
          />
          {family}
        </label>
      ))}
    </fieldset>
  );
}

function selectionsFor(codes: string[], families: FamiliesByCode, restricted: boolean) {
  return restricted ? codes.map((code) => ({ code, families: families[code] })) : [];
}

function WorkspaceFamiliesForm(props: EditorProps) {
  const { data, onSave } = props;
  const policy = data.independent_policy;
  const [families, setFamilies] = useState<FamiliesByCode>(() => initialFamilies(data));
  const [restricted, setRestricted] = useState(policy?.restrict_codes_by_family ?? false);
  const codes = data.group.codes;
  function submit() {
    const codeFamilies = selectionsFor(codes, families, restricted);
    if (codeFamilies.some((entry) => !entry.families.length))
      return 'Selecciona al menos una familia por código.';
    if (!policy) return;
    onSave({
      independent_policy: {
        ...policyWrite(policy),
        restrict_codes_by_family: restricted,
        code_families: codeFamilies,
      },
    });
  }
  function select(code: string, family: string, checked: boolean) {
    setFamilies((current) => ({
      ...current,
      [code]: checked
        ? [...current[code], family]
        : current[code].filter((value) => value !== family),
    }));
  }
  return (
    <WorkspaceEditForm {...props} onSubmit={submit}>
      <label className="cw-inline-check">
        <input
          type="checkbox"
          checked={restricted}
          onChange={(event) => setRestricted(event.target.checked)}
        />
        Limitar por familia
      </label>
      {restricted &&
        codes.map((code) => (
          <FamilyCodeOptions
            key={code}
            code={code}
            families={data.available_families}
            selected={families[code]}
            onChange={(family, checked) => select(code, family, checked)}
          />
        ))}
    </WorkspaceEditForm>
  );
}

const editorModes = {
  name: { title: 'Editar componente', Form: WorkspaceNameForm },
  add: { title: 'Añadir código', Form: WorkspaceAddForm },
  families: { title: 'Familias permitidas', Form: WorkspaceFamiliesForm },
};

export function WorkspaceEditor(props: EditorProps) {
  const { editor, data, onClose, busy } = props;
  const { title, Form } = editorModes[editor];
  return (
    <Modal
      title={title}
      description={data.group.component}
      open
      onClose={onClose}
      layer={1}
      busy={busy}
    >
      <Form {...props} />
    </Modal>
  );
}
