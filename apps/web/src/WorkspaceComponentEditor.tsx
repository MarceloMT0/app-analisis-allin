import { useState } from 'react';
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
export function WorkspaceEditor({
  editor,
  data,
  systems,
  variants,
  busy,
  error,
  onClose,
  onSave,
}: {
  editor: Editor;
  data: ControlledComponentDetail;
  systems: string[];
  variants: ComponentVariant[];
  busy: boolean;
  error: Error | null;
  onClose: () => void;
  onSave: (value: Change) => void;
}) {
  const policy = data.independent_policy;
  const [name, setName] = useState(data.group.component);
  const [system, setSystem] = useState(
    data.group.system || (data.group.systems.length === 1 ? data.group.systems[0] : ''),
  );
  const [code, setCode] = useState('');
  const [variantId, setVariantId] = useState('');
  const [families, setFamilies] = useState<Record<string, string[]>>(() =>
    editor === 'families'
      ? Object.fromEntries(
          data.group.codes.map((code) => [
            code,
            policy?.code_families.find((row) => row.code === code)?.families ??
              data.available_families,
          ]),
        )
      : {},
  );
  const [restrictFamilies, setRestrictFamilies] = useState(
    policy?.restrict_codes_by_family ?? false,
  );
  const [localError, setLocalError] = useState('');
  const titles = {
    name: 'Editar componente',
    add: 'Añadir código',
    families: 'Familias permitidas',
  };
  function submit() {
    setLocalError('');
    if (editor === 'name') {
      if (!name.trim() || !system.trim()) {
        setLocalError('Completa nombre y sistema.');
        return;
      }
      onSave({ component: name.trim().toUpperCase(), system: system.trim().toUpperCase() });
      return;
    }
    if (editor === 'add') {
      const next = [...data.group.codes, code.trim().toUpperCase()];
      if (!code.trim() || new Set(next).size !== next.length) {
        setLocalError('Revisa el código.');
        return;
      }
      onSave({
        codes: next.sort(),
        ...(variantId
          ? {
              variant_assignments: [
                {
                  code: code.trim().toUpperCase(),
                  variant_id: variantId,
                  variant_expected_version: variants.find((v) => v.id === variantId)!.version,
                  expected_version: null,
                },
              ],
            }
          : {}),
        ...(policy?.restrict_codes_by_family
          ? {
              independent_policy: {
                ...policyWrite(policy),
                code_families: [
                  ...policy.code_families,
                  { code: code.trim().toUpperCase(), families: data.available_families },
                ],
              },
            }
          : {}),
      });
      return;
    }
    if (editor === 'families') {
      if (restrictFamilies && data.group.codes.some((code) => !families[code]?.length)) {
        setLocalError('Selecciona al menos una familia por código.');
        return;
      }
      onSave({
        independent_policy: {
          ...policyWrite(policy!),
          restrict_codes_by_family: restrictFamilies,
          code_families: restrictFamilies
            ? data.group.codes.map((code) => ({ code, families: families[code] }))
            : [],
        },
      });
      return;
    }
  }
  return (
    <Modal
      title={titles[editor]}
      description={data.group.component}
      open
      onClose={onClose}
      layer={1}
      busy={busy}
    >
      <form
        className="cw-form"
        onSubmit={(event) => {
          event.preventDefault();
          submit();
        }}
      >
        {editor === 'name' && (
          <div className="cw-fields">
            <label>
              Nombre
              <input required value={name} onChange={(e) => setName(e.target.value)} />
            </label>
            <label>
              Sistema
              <input
                required
                aria-label="Sistema"
                list="cw-systems"
                value={system}
                onChange={(e) => setSystem(e.target.value)}
              />
              <datalist id="cw-systems">
                {systems.map((value) => (
                  <option key={value}>{value}</option>
                ))}
              </datalist>
            </label>
          </div>
        )}
        {editor === 'add' && (
          <>
            <label>
              Código ERP
              <input
                required
                autoFocus
                value={code}
                onChange={(e) => setCode(e.target.value.toUpperCase())}
              />
            </label>
            <label>
              Variante
              <select value={variantId} onChange={(e) => setVariantId(e.target.value)}>
                <option value="">Sin variante</option>
                {variants
                  .filter((v) => v.system === system)
                  .map((v) => (
                    <option key={v.id} value={v.id}>
                      {v.name}
                    </option>
                  ))}
              </select>
            </label>
          </>
        )}
        {editor === 'families' && (
          <label className="cw-inline-check">
            <input
              type="checkbox"
              checked={restrictFamilies}
              onChange={(e) => setRestrictFamilies(e.target.checked)}
            />
            Limitar por familia
          </label>
        )}
        {editor === 'families' &&
          restrictFamilies &&
          data.group.codes.map((code) => (
            <fieldset className="cw-family-options" key={code}>
              <legend>{code}</legend>
              {data.available_families.map((family) => (
                <label key={family}>
                  <input
                    type="checkbox"
                    checked={families[code]?.includes(family) ?? false}
                    onChange={(e) =>
                      setFamilies((current) => ({
                        ...current,
                        [code]: e.target.checked
                          ? [...(current[code] ?? []), family]
                          : (current[code] ?? []).filter((value) => value !== family),
                      }))
                    }
                  />
                  {family}
                </label>
              ))}
            </fieldset>
          ))}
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
    </Modal>
  );
}
