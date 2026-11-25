import { kilometers } from './distanceFormat';
import { useState } from 'react';
import { Pencil, Plus } from 'lucide-react';
import type { ControlledComponentDetail } from './api';
import { ErrorBox, Modal } from './ui';
import type { CompatibilityPolicy, ComponentVariant, TechnicalCatalog } from './technicalApi';
import type { FrequencyException, WorkspaceData, WorkspacePatch } from './componentWorkspaceApi';
import { WorkspaceMenu } from './WorkspaceMenu';
import { WorkspaceFrequencyException, frequencyConditions } from './WorkspaceFrequencyException';

export function WorkspaceFrequencies({
  data,
  system,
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
    variant: ComponentVariant | null;
    item: FrequencyException | null;
  } | null>(null);
  const [deleting, setDeleting] = useState<{
    variant: ComponentVariant | null;
    item: FrequencyException;
  } | null>(null);
  const [codeEdit, setCodeEdit] = useState<{ codes: string[]; value: string } | null>(null);
  if (!active) return null;
  const rules = (variant: ComponentVariant | null) =>
    workspace.settings.frequency_exceptions?.[variant?.id ?? 'component'] ?? [];
  const patch = (scope: 'component' | 'variant', id: string, km: number | null) =>
    onPatch({
      action: 'frequency',
      scope,
      frequency_km: km,
      ...(scope === 'variant'
        ? { variant_id: id, variant_expected_version: variants.find((v) => v.id === id)?.version }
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
        <strong>{km != null ? kilometers(km) + ' km' : 'Sin frecuencia definida'}</strong>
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
  function exceptionControls(variant: ComponentVariant | null) {
    const items = rules(variant);
    return (
      <>
        {items.length > 0 && (
          <div className="cw-frequency-exceptions">
            <h4>Excepciones</h4>
            {items.map((item) => {
              const conditions = frequencyConditions(item.conditions, catalog);
              return (
                <article className="cw-frequency-exception" key={item.id}>
                  <div>
                    <small>Si</small>
                    <strong>{conditions}</strong>
                  </div>
                  <strong>{kilometers(item.frequency_km)} km</strong>
                  <button
                    className="text-button"
                    disabled={busy || !catalog}
                    aria-label={'Editar excepción ' + conditions}
                    onClick={() => setException({ variant, item })}
                  >
                    Editar
                  </button>
                  <WorkspaceMenu label={'Opciones de excepción ' + conditions}>
                    <button disabled={busy} onClick={() => setDeleting({ variant, item })}>
                      Eliminar excepción
                    </button>
                  </WorkspaceMenu>
                </article>
              );
            })}
          </div>
        )}
        <button
          className="button secondary cw-add-exception"
          disabled={busy || !catalog}
          onClick={() => setException({ variant, item: null })}
          aria-label={'Añadir excepción a ' + (variant?.name ?? 'Frecuencia general')}
        >
          <Plus size={17} />
          Añadir excepción
        </button>
      </>
    );
  }
  const editedVariant = exception?.variant;
  const previewCode = !exception
    ? undefined
    : editedVariant
      ? policies.find((p) => p.variant_id === editedVariant.id && !p.association_conflict)?.code
      : data.codes.find(({ item }) => {
          const origin = workspace.frequency_results[item.code]?.origin;
          return (
            item.effective_system === system &&
            (origin === 'component' || origin === 'existing' || origin === 'undefined')
          );
        })?.item.code;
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
          {exceptionControls(null)}
        </header>
        <div className="cw-frequency-variants">
          {variants.map((variant) => {
            const own = Object.hasOwn(workspace.settings.variant_frequencies, variant.id);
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
                {exceptionControls(variant)}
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
              <span>{kilometers(km)} km</span>
              <button
                className="text-button"
                disabled={busy}
                onClick={() => setCodeEdit({ codes: [code], value: String(km) })}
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
      {codeEdit && (
        <Modal
          open
          title="Editar frecuencia del código"
          description={codeEdit.codes.join(' · ')}
          onClose={() => setCodeEdit(null)}
          busy={busy}
        >
          <form
            className="form"
            onSubmit={async (e) => {
              e.preventDefault();
              try {
                await onPatch({
                  action: 'frequency',
                  scope: 'code',
                  codes: codeEdit.codes,
                  code: codeEdit.codes[0],
                  frequency_km: Number(codeEdit.value),
                });
                setCodeEdit(null);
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
                value={codeEdit.value}
                onChange={(e) => setCodeEdit({ ...codeEdit, value: e.target.value })}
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
          system={exception.variant?.system ?? system}
          variant={exception.variant}
          item={exception.item}
          rules={rules(exception.variant)}
          workspace={workspace}
          catalog={catalog}
          code={previewCode}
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
          <p>Se volverá a evaluar la frecuencia aplicable a cada bus.</p>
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
                    rules(deleting.variant).filter((r) => r.id !== deleting.item.id),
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
