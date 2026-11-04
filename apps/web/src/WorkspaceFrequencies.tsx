import { useState } from 'react';
import { Pencil, Plus } from 'lucide-react';
import { number, type ControlledComponentDetail } from './api';
import { ErrorBox, Modal } from './ui';
import type { CompatibilityPolicy, ComponentVariant, TechnicalCatalog } from './technicalApi';
import type { FrequencyException, WorkspaceData, WorkspacePatch } from './componentWorkspaceApi';
import { WorkspaceMenu } from './WorkspaceMenu';
import { WorkspaceFrequencyException, frequencyConditions } from './WorkspaceFrequencyException';

export function WorkspaceFrequencies({
  data,
  workspace,
  variants,
  policies,
  catalog,
  onPatch,
  busy,
  error,
  initialCode,
  onEdited,
  active = true,
}: {
  data: ControlledComponentDetail;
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
}) {
  const initialVariant = policies.find(
    (p) => p.code === initialCode && !p.association_conflict,
  )?.variant_id;
  const [editing, setEditing] = useState<{
    scope: 'component' | 'variant';
    id: string;
    value: string;
  } | null>(() =>
    initialCode
      ? {
          scope: initialVariant ? 'variant' : 'component',
          id: initialVariant ?? 'component',
          value: String(workspace.frequency_results[initialVariant ?? 'component']?.km ?? ''),
        }
      : null,
  );
  const [exception, setException] = useState<{
    variant: ComponentVariant;
    item: FrequencyException | null;
  } | null>(null);
  const [deleting, setDeleting] = useState<{
    variant: ComponentVariant;
    item: FrequencyException;
  } | null>(null);
  const [familyEdit, setFamilyEdit] = useState<{
    family: string;
    codes: string[];
    value: string;
  } | null>(null);
  if (!active) return null;
  const rules = (id: string) => workspace.settings.frequency_exceptions?.[id] ?? [];
  const patch = (scope: 'component' | 'variant', id: string, km: number | null) =>
    onPatch({
      action: 'frequency',
      scope,
      frequency_km: km,
      ...(scope === 'variant'
        ? { variant_id: id, variant_expected_version: variants.find((v) => v.id === id)?.version }
        : {}),
    });
  const saveExceptions = (variant: ComponentVariant, items: FrequencyException[]) =>
    onPatch({
      action: 'frequency_exceptions',
      scope: 'variant',
      variant_id: variant.id,
      variant_expected_version: variant.version,
      frequency_exceptions: items,
    });
  function value(scope: 'component' | 'variant', id: string, label: string) {
    if (editing?.scope === scope && editing.id === id)
      return (
        <form
          className="cw-frequency-edit"
          onSubmit={async (e) => {
            e.preventDefault();
            try {
              await patch(scope, id, Number(editing.value));
              setEditing(null);
            } catch {
              /* retain draft */
            }
          }}
        >
          <label>
            Cambio cada
            <div className="cw-unit-input">
              <input
                autoFocus
                type="number"
                aria-label={'Frecuencia en km de ' + label}
                value={editing.value}
                min="1"
                max="10000000"
                step="any"
                required
                onChange={(e) => setEditing({ ...editing, value: e.target.value })}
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
              onClick={() => setEditing(null)}
            >
              Cancelar
            </button>
          </div>
        </form>
      );
    const km = workspace.frequency_results[id]?.km;
    return (
      <div className="cw-frequency-value">
        <strong>{km != null ? number(km) + ' km' : 'Sin definir'}</strong>
        <button
          className="text-button"
          disabled={busy}
          aria-label={'Editar frecuencia de ' + label}
          onClick={() => {
            setEditing({ scope, id, value: String(km ?? '') });
            onEdited();
          }}
        >
          <Pencil size={17} />
          Editar
        </button>
      </div>
    );
  }
  return (
    <div className="cw-frequencies cw-frequency-hierarchy">
      {error && <ErrorBox error={error} />}
      <section
        className="cw-frequency-container"
        aria-label={'Frecuencias de ' + data.group.component}
      >
        <header className="cw-frequency-general">
          <h3>Frecuencia general</h3>
          {value('component', 'component', 'Frecuencia general')}
        </header>
        {Object.keys(workspace.settings.family_frequencies ?? {}).length > 0 && (
          <section className="cw-frequency-variant" aria-label="Excepciones por familia y código">
            <h3>Excepciones por familia y código</h3>
            {Object.entries(workspace.settings.family_frequencies ?? {}).map(([family, rules]) => {
              const groups = new Map<number | null, string[]>();
              Object.entries(rules).forEach(([code, km]) =>
                groups.set(km, [...(groups.get(km) ?? []), code]),
              );
              return (
                <div key={family} className="cw-frequency-variant">
                  <h4>{family}</h4>
                  {[...groups].map(([km, codes]) => (
                    <div className="cw-frequency-exception" key={String(km)}>
                      <div>
                        <strong>{km == null ? 'Por revisar' : number(km) + ' km'}</strong>
                        <small>{codes.join(', ')}</small>
                      </div>
                      <button
                        className="text-button"
                        disabled={busy}
                        onClick={() => setFamilyEdit({ family, codes, value: String(km ?? '') })}
                      >
                        Editar
                      </button>
                      <button
                        className="text-button"
                        disabled={busy}
                        onClick={() =>
                          void onPatch({
                            action: 'family_frequency',
                            family,
                            codes,
                            inherit: true,
                          }).catch(() => {})
                        }
                      >
                        Usar general
                      </button>
                    </div>
                  ))}
                </div>
              );
            })}
          </section>
        )}
        <div className="cw-frequency-variants">
          {variants.map((variant) => {
            const own = Object.hasOwn(workspace.settings.variant_frequencies, variant.id),
              items = rules(variant.id);
            return (
              <section
                className="cw-frequency-variant"
                key={variant.id}
                aria-label={'Frecuencia de ' + variant.name}
              >
                <header>
                  <div>
                    <h3>{variant.name}</h3>
                    <small className="cw-caption">
                      {own ? 'Frecuencia de la variante' : 'Usa la frecuencia general'}
                    </small>
                  </div>
                  {value('variant', variant.id, variant.name)}
                </header>
                {own && (
                  <div className="cw-frequency-inherit">
                    <button
                      className="text-button"
                      disabled={busy}
                      onClick={() => void patch('variant', variant.id, null).catch(() => {})}
                    >
                      Usar general
                    </button>
                  </div>
                )}
                {items.length > 0 && (
                  <div className="cw-frequency-exceptions">
                    <h4>Excepciones</h4>
                    {items.map((item) => (
                      <article className="cw-frequency-exception" key={item.id}>
                        <div>
                          <small>Si</small>
                          <strong>{frequencyConditions(item.conditions, catalog)}</strong>
                        </div>
                        <strong>{number(item.frequency_km)} km</strong>
                        <button
                          className="text-button"
                          disabled={busy || !catalog}
                          aria-label={
                            'Editar excepción ' + frequencyConditions(item.conditions, catalog)
                          }
                          onClick={() => setException({ variant, item })}
                        >
                          Editar
                        </button>
                        <WorkspaceMenu
                          label={
                            'Opciones de excepción ' + frequencyConditions(item.conditions, catalog)
                          }
                        >
                          <button disabled={busy} onClick={() => setDeleting({ variant, item })}>
                            Eliminar excepción
                          </button>
                        </WorkspaceMenu>
                      </article>
                    ))}
                  </div>
                )}
                <button
                  className="button secondary cw-add-exception"
                  disabled={busy || !catalog}
                  onClick={() => setException({ variant, item: null })}
                  aria-label={'Añadir excepción a ' + variant.name}
                >
                  <Plus size={17} />
                  Añadir excepción
                </button>
              </section>
            );
          })}
        </div>
      </section>
      {Object.keys(workspace.settings.code_frequencies).length > 0 && (
        <details className="cw-legacy-frequencies">
          <summary>
            Excepciones por código ({Object.keys(workspace.settings.code_frequencies).length})
          </summary>
          {Object.entries(workspace.settings.code_frequencies).map(([code, km]) => (
            <div key={code}>
              <strong>{code}</strong>
              <span>{number(km)} km</span>
              <button
                className="text-button"
                disabled={busy}
                onClick={() => setFamilyEdit({ family: '', codes: [code], value: String(km) })}
              >
                Editar
              </button>
              <button
                className="text-button"
                disabled={busy}
                onClick={() =>
                  void onPatch({
                    action: 'frequency',
                    scope: 'code',
                    code,
                    frequency_km: null,
                  }).catch(() => {})
                }
              >
                Usar frecuencia heredada
              </button>
            </div>
          ))}
        </details>
      )}
      {familyEdit && (
        <Modal
          open
          title="Editar excepción"
          description={[familyEdit.family, ...familyEdit.codes].filter(Boolean).join(' · ')}
          onClose={() => setFamilyEdit(null)}
          busy={busy}
        >
          <form
            className="form"
            onSubmit={async (e) => {
              e.preventDefault();
              try {
                await onPatch({
                  action: familyEdit.family ? 'family_frequency' : 'frequency',
                  scope: 'code',
                  family: familyEdit.family,
                  codes: familyEdit.codes,
                  code: familyEdit.codes[0],
                  frequency_km: Number(familyEdit.value),
                });
                setFamilyEdit(null);
              } catch {
                /* retain draft */
              }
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
                value={familyEdit.value}
                onChange={(e) => setFamilyEdit({ ...familyEdit, value: e.target.value })}
              />
            </label>
            <button className="button primary" disabled={busy}>
              Guardar
            </button>
          </form>
        </Modal>
      )}
      {exception && catalog && (
        <WorkspaceFrequencyException
          component={data.group.component}
          system={exception.variant.system}
          variant={exception.variant}
          item={exception.item}
          rules={rules(exception.variant.id)}
          workspace={workspace}
          catalog={catalog}
          code={
            policies.find((p) => p.variant_id === exception.variant.id && !p.association_conflict)
              ?.code
          }
          busy={busy}
          error={error}
          onClose={() => setException(null)}
          onSave={(items) => saveExceptions(exception.variant, items)}
        />
      )}
      {deleting && (
        <Modal
          title="Eliminar excepción"
          description={frequencyConditions(deleting.item.conditions, catalog)}
          open
          onClose={() => setDeleting(null)}
          busy={busy}
        >
          <p>Se usará la frecuencia de {deleting.variant.name}.</p>
          {error && <ErrorBox error={error} />}
          <div className="cw-exception-actions">
            <button className="button secondary" disabled={busy} onClick={() => setDeleting(null)}>
              Cancelar
            </button>
            <button
              className="button primary"
              disabled={busy}
              onClick={async () => {
                try {
                  await saveExceptions(
                    deleting.variant,
                    rules(deleting.variant.id).filter((r) => r.id !== deleting.item.id),
                  );
                  setDeleting(null);
                } catch {
                  /* retain dialog */
                }
              }}
            >
              Eliminar excepción
            </button>
          </div>
        </Modal>
      )}
    </div>
  );
}
