import { useState } from 'react';
import {
  type ControlledComponentDetail,
  type IndependentComponentPolicy,
  type RepeatedOutputQuotaPolicy,
} from './api';
import { ErrorBox, Modal } from './ui';
import type { ComponentVariant } from './technicalApi';

export type Editor = {
  type: 'name' | 'add' | 'remove' | 'family' | 'base' | 'exception' | 'quota' | 'families';
  code?: string;
  family?: string;
  index?: number;
};
type PolicyWrite = Omit<IndependentComponentPolicy, 'reason' | 'version'> & {
  expected_version: number | null;
};
type QuotaWrite = Omit<RepeatedOutputQuotaPolicy, 'version' | 'effective_limit' | 'reason'> & {
  expected_version: number | null;
};
export type Change = {
  expected_batch_key?: string;
  classification_versions?: Record<string, number | null>;
  require_unclassified_codes?: string[];
  component?: string;
  system?: string;
  codes?: string[];
  frequencies?: { family: string; frequency_km: number; expected_version: number | null }[];
  independent_policy?: PolicyWrite;
  output_quota_policies?: QuotaWrite[];
  variant_assignments?: {
    code: string;
    variant_id: string;
    variant_expected_version: number;
    expected_version: number | null;
  }[];
};

function quotaWrite(value: RepeatedOutputQuotaPolicy): QuotaWrite {
  const { version, reason: _reason, effective_limit: _limit, ...rest } = value;
  return { ...rest, expected_version: version };
}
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
  const activeCodes = data.group.codes.filter(
    (code) => data.codes.find((row) => row.item.code === code)?.item.is_active !== false,
  );
  const rule = policy?.frequency_rules[editor.index ?? -1];
  const quota = data.output_quota_policies[editor.index ?? -1];
  const currentFrequency = data.frequencies.find((row) => row.family === editor.family);
  const [name, setName] = useState(data.group.component);
  const [system, setSystem] = useState(
    data.group.system || (data.group.systems.length === 1 ? data.group.systems[0] : ''),
  );
  const [code, setCode] = useState(editor.code || rule?.code || '');
  const [variantId, setVariantId] = useState('');
  const [family, setFamily] = useState(
    editor.family ||
      rule?.family ||
      quota?.family ||
      data.available_families.find(
        (family) => !data.output_quota_policies.some((value) => value.family === family),
      ) ||
      data.available_families[0] ||
      '',
  );
  const dimensions =
    policy?.vary_by_code && policy.vary_by_family
      ? 'both'
      : policy?.vary_by_code
        ? 'code'
        : 'family';
  const [scope, setScope] = useState(dimensions);
  const [frequency, setFrequency] = useState(
    String(
      currentFrequency?.frequency_km ?? rule?.frequency_km ?? policy?.default_frequency_km ?? '',
    ),
  );
  const [type, setType] = useState(quota?.policy_type ?? 'liquid');
  const [unit, setUnit] = useState(quota?.unit ?? 'GLN');
  const [amount, setAmount] = useState(String(quota?.quota_quantity ?? '1'));
  const [windowKm, setWindowKm] = useState(String(quota?.window_km ?? 15000));
  const [margin, setMargin] = useState(String(quota?.tolerance_percent ?? 20));
  const [samples, setSamples] = useState(String(quota?.minimum_samples ?? 10));
  const [families, setFamilies] = useState<Record<string, string[]>>(
    Object.fromEntries(
      data.group.codes.map((code) => [
        code,
        policy?.code_families.find((row) => row.code === code)?.families ?? data.available_families,
      ]),
    ),
  );
  const [restrictFamilies, setRestrictFamilies] = useState(
    policy?.restrict_codes_by_family ?? false,
  );
  const [localError, setLocalError] = useState('');
  const titles = {
    name: 'Editar componente',
    add: 'Añadir código',
    remove: 'Quitar código',
    family: 'Frecuencia por familia',
    base: 'Frecuencia general',
    exception: 'Excepción de frecuencia',
    quota: 'Control de consumo',
    families: 'Familias permitidas',
  };
  function submit(remove = false) {
    setLocalError('');
    if (editor.type === 'name') {
      if (!name.trim() || !system.trim()) {
        setLocalError('Completa nombre y sistema.');
        return;
      }
      onSave({ component: name.trim().toUpperCase(), system: system.trim().toUpperCase() });
      return;
    }
    if (editor.type === 'add' || editor.type === 'remove') {
      const next =
        editor.type === 'add'
          ? [...data.group.codes, code.trim().toUpperCase()]
          : data.group.codes.filter((value) => value !== editor.code);
      if (!code.trim() || new Set(next).size !== next.length) {
        setLocalError('Revisa el código.');
        return;
      }
      onSave({
        codes: next.sort(),
        ...(editor.type === 'add' && variantId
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
        ...(policy && editor.type === 'remove'
          ? {
              independent_policy: {
                ...policyWrite(policy),
                frequency_rules: policy.frequency_rules.filter(
                  (value) => value.code !== editor.code,
                ),
                code_families: policy.code_families.filter((value) => value.code !== editor.code),
              },
            }
          : {}),
        ...(policy?.restrict_codes_by_family && editor.type === 'add'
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
    if (editor.type === 'quota') {
      const next = data.output_quota_policies.map(quotaWrite);
      if (remove) next.splice(editor.index!, 1);
      else {
        if (
          !family ||
          !unit.trim() ||
          !(Number(windowKm) > 0) ||
          !(Number(samples) >= 3) ||
          (type === 'liquid' ? !(Number(margin) >= 0) : !(Number(amount) > 0))
        ) {
          setLocalError('Revisa los valores del control.');
          return;
        }
        const value: QuotaWrite = {
          family,
          policy_type: type,
          unit: unit.trim().toUpperCase(),
          quota_quantity: type === 'liquid' ? null : Number(amount),
          window_km: Number(windowKm),
          tolerance_percent: type === 'liquid' ? Number(margin) : 0,
          minimum_samples: Number(samples),
          expected_version: quota?.version ?? null,
        };
        if (editor.index == null) next.push(value);
        else next[editor.index] = value;
      }
      onSave({ output_quota_policies: next });
      return;
    }
    if (editor.type === 'families') {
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
    if (!remove && (!(Number(frequency) > 0) || Number(frequency) > 10_000_000)) {
      setLocalError('Indica una frecuencia válida.');
      return;
    }
    if (editor.type === 'family') {
      onSave({
        frequencies: [
          {
            family: editor.family!,
            frequency_km: Number(frequency),
            expected_version: currentFrequency?.override_version ?? null,
          },
        ],
      });
      return;
    }
    const next: PolicyWrite = policy
      ? policyWrite(policy)
      : {
          default_frequency_km: Number(frequency),
          vary_by_code: false,
          vary_by_family: false,
          restrict_codes_by_family: false,
          frequency_rules: [],
          code_families: [],
          expected_version: null,
        };
    if (editor.type === 'base') next.default_frequency_km = Number(frequency);
    if (editor.type === 'exception') {
      if (remove)
        next.frequency_rules = next.frequency_rules.filter((_, index) => index !== editor.index);
      else {
        const ruleCode = scope === 'family' ? '' : code || activeCodes[0] || '';
        const ruleFamily = scope === 'code' ? '' : family;
        if ((scope !== 'family' && !ruleCode) || (scope !== 'code' && !ruleFamily)) {
          setLocalError('Selecciona código o familia.');
          return;
        }
        next.vary_by_code = scope !== 'family';
        next.vary_by_family = scope !== 'code';
        next.frequency_rules = next.frequency_rules.filter(
          (row, index) =>
            index !== editor.index && (row.code !== ruleCode || row.family !== ruleFamily),
        );
        next.frequency_rules.push({
          code: ruleCode,
          family: ruleFamily,
          frequency_km: Number(frequency),
        });
      }
    }
    onSave({ independent_policy: next });
  }
  return (
    <Modal
      title={titles[editor.type]}
      description={editor.code || data.group.component}
      open
      onClose={onClose}
      layer={1}
      busy={busy}
    >
      <form
        className="cw-form"
        onInvalidCapture={(event) => {
          const details = (event.target as HTMLElement).closest('details');
          if (details) details.open = true;
        }}
        onSubmit={(event) => {
          event.preventDefault();
          submit();
        }}
      >
        {editor.type === 'name' && (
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
        {editor.type === 'add' && (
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
        {editor.type === 'remove' && <p>El código quedará sin clasificar.</p>}
        {editor.type === 'exception' && (
          <>
            <label>
              Aplicar a
              <select
                aria-label="Aplicar a"
                value={scope}
                disabled={Boolean(policy?.frequency_rules.length)}
                onChange={(e) => setScope(e.target.value)}
              >
                <option value="family">Familia</option>
                <option value="code">Código</option>
                <option value="both">Código + familia</option>
              </select>
            </label>
            <div className="cw-fields">
              {scope !== 'family' && (
                <label>
                  Código
                  <select
                    aria-label="Código"
                    value={code || activeCodes[0] || ''}
                    onChange={(e) => setCode(e.target.value)}
                  >
                    {data.group.codes
                      .filter((value) => activeCodes.includes(value) || value === code)
                      .map((value) => (
                        <option key={value}>{value}</option>
                      ))}
                  </select>
                </label>
              )}
              {scope !== 'code' && (
                <label>
                  Familia
                  <select
                    aria-label="Familia"
                    value={family}
                    onChange={(e) => setFamily(e.target.value)}
                  >
                    {data.available_families.map((value) => (
                      <option key={value}>{value}</option>
                    ))}
                  </select>
                </label>
              )}
            </div>
          </>
        )}
        {['base', 'family', 'exception'].includes(editor.type) && (
          <label>
            Cada (km)
            <input
              required
              type="number"
              min="1"
              max="10000000"
              step="any"
              value={frequency}
              onChange={(e) => setFrequency(e.target.value)}
            />
          </label>
        )}
        {editor.type === 'quota' && (
          <>
            <div className="cw-fields">
              <label>
                Familia
                <select
                  aria-label="Familia"
                  value={family}
                  disabled={Boolean(quota)}
                  onChange={(e) => setFamily(e.target.value)}
                >
                  {data.available_families
                    .filter(
                      (value) =>
                        value === quota?.family ||
                        !data.output_quota_policies.some((row) => row.family === value),
                    )
                    .map((value) => (
                      <option key={value}>{value}</option>
                    ))}
                </select>
              </label>
              <label>
                Tipo
                <select value={type} onChange={(e) => setType(e.target.value as typeof type)}>
                  <option value="liquid">Líquido</option>
                  <option value="installed_units">Unidades instaladas</option>
                </select>
              </label>
              <label>
                Unidad exacta
                <input
                  required
                  maxLength={50}
                  value={unit}
                  onChange={(e) => setUnit(e.target.value.toUpperCase())}
                />
              </label>
              {type === 'liquid' ? (
                <label>
                  Tolerancia (%)
                  <input
                    required
                    type="number"
                    min="0"
                    max="1000"
                    step="any"
                    value={margin}
                    onChange={(e) => setMargin(e.target.value)}
                  />
                </label>
              ) : (
                <label>
                  Capacidad (unidades)
                  <input
                    required
                    type="number"
                    min="0.001"
                    max="1000000"
                    step="any"
                    value={amount}
                    onChange={(e) => setAmount(e.target.value)}
                  />
                </label>
              )}
            </div>
            <details>
              <summary>Más opciones</summary>
              <div className="cw-fields">
                <label>
                  Ventana (km)
                  <input
                    required
                    type="number"
                    min="1"
                    max="10000000"
                    value={windowKm}
                    onChange={(e) => setWindowKm(e.target.value)}
                  />
                </label>
                <label>
                  Vehículos de referencia
                  <input
                    required
                    type="number"
                    min="3"
                    max="10000"
                    value={samples}
                    onChange={(e) => setSamples(e.target.value)}
                  />
                </label>
              </div>
            </details>
          </>
        )}
        {editor.type === 'families' && (
          <label className="cw-inline-check">
            <input
              type="checkbox"
              checked={restrictFamilies}
              onChange={(e) => setRestrictFamilies(e.target.checked)}
            />
            Limitar por familia
          </label>
        )}
        {editor.type === 'families' &&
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
          {editor.index != null && (
            <button
              type="button"
              className="text-button cw-delete"
              disabled={busy}
              onClick={() => submit(true)}
            >
              Eliminar
            </button>
          )}
          <button className="button secondary" type="button" disabled={busy} onClick={onClose}>
            Cancelar
          </button>
          <button className="button primary" disabled={busy}>
            {busy ? 'Guardando…' : editor.type === 'remove' ? 'Quitar código' : 'Guardar'}
          </button>
        </div>
      </form>
    </Modal>
  );
}
