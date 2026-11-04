import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Pencil } from 'lucide-react';
import { workspaceApi } from './componentWorkspaceApi';
import { ErrorBox } from './ui';

const formatter = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 6 });
type Source = 'excel' | 'override' | 'default' | 'conflict' | 'component' | 'variant';
type Level = { quantity: number | null; source: Source; own: boolean; units: string[] };
type Item = {
  code: string;
  description: string;
  quantity: number | null;
  imported_quantities: number[];
  units: string[];
  source: Source;
  version: number | null;
  variant_id: string | null;
  is_active: boolean;
  inherited_quantity: number | null;
  inherited_source: Source;
};
type Variant = Level & { id: string; name: string; version: number };
type Settings = {
  batch_key: string;
  items: Item[];
  general: Level;
  variants: Variant[];
  settings_version: number | null;
};
type Scope = 'component' | 'variant' | 'code';
type Draft = {
  scope: Scope;
  id: string;
  quantity: string;
  version: number | null;
  batch: string;
  variantVersion?: number;
};
const unitLabel = (units: string[]) => (units.length === 1 ? units[0] : 'unidad ERP');

export function MinimumChange({ component, system }: { component: string; system: string }) {
  const client = useQueryClient();
  const key = ['component-minimum-quantities', component, system];
  const [draft, setDraft] = useState<Draft | null>(null);
  const [message, setMessage] = useState('');
  const [opened, setOpened] = useState<Set<string>>(() => new Set());
  const settings = useQuery({
    queryKey: key,
    queryFn: ({ signal }) =>
      workspaceApi<Settings>('/cantidades-minimas?' + new URLSearchParams({ component, system }), {
        signal,
      }),
  });
  const data = settings.data;
  const save = useMutation({
    onMutate: () => client.cancelQueries({ queryKey: key }),
    mutationFn: ({ edit, restore }: { edit: Draft; restore: boolean }) =>
      workspaceApi<Settings>('/cantidades-minimas', {
        method: 'PUT',
        body: JSON.stringify({
          component,
          system,
          scope: edit.scope,
          ...(edit.scope === 'code'
            ? { code: edit.id }
            : edit.scope === 'variant'
              ? { variant_id: edit.id, variant_expected_version: edit.variantVersion }
              : {}),
          quantity: restore ? null : Number(edit.quantity),
          expected_version: edit.version,
          expected_batch_key: edit.batch,
        }),
      }),
    onSuccess: (next) => {
      client.setQueryData(key, next);
      void client.invalidateQueries({ queryKey: ['components-history'] });
      setDraft(null);
      setMessage('Guardado. La ficha se actualizará al terminar el cálculo.');
    },
  });
  function editFor(scope: Scope, id: string, value: number | null, version?: number): Draft {
    return {
      scope,
      id,
      quantity: value == null ? '' : String(value),
      batch: data!.batch_key,
      version:
        scope === 'code' ? data!.items.find((i) => i.code === id)!.version : data!.settings_version,
      variantVersion: version,
    };
  }
  function restore(edit: Draft) {
    save.reset();
    setMessage('');
    if (draft?.scope === edit.scope && draft.id === edit.id) edit = draft;
    setDraft(edit);
    save.mutate({ edit, restore: true });
  }
  function blocked(scope: Scope, id: string) {
    return save.isPending || (draft !== null && (draft.scope !== scope || draft.id !== id));
  }
  function value(
    scope: Scope,
    id: string,
    label: string,
    quantity: number | null,
    units: string[],
    version?: number,
  ) {
    return draft?.scope === scope && draft.id === id ? (
      <form
        className="cw-frequency-edit"
        onSubmit={(event) => {
          event.preventDefault();
          save.mutate({ edit: draft, restore: false });
        }}
      >
        <label>
          Cantidad mínima
          <div className="cw-unit-input">
            <input
              autoFocus
              aria-label={`Cantidad mínima de ${label}`}
              type="number"
              min="0.000001"
              max="1000000"
              step="0.000001"
              required
              value={draft.quantity}
              onChange={(event) => setDraft({ ...draft, quantity: event.target.value })}
            />
            <span>{unitLabel(units)}</span>
          </div>
        </label>
        {save.error && <ErrorBox error={save.error} />}
        <div className="cw-inline-actions">
          <button className="button primary" disabled={save.isPending}>
            Guardar mínimo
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
    ) : (
      <div className={`cw-frequency-value ${scope !== 'code' ? 'cw-frequency-large' : ''}`}>
        <div>
          <strong>
            {quantity == null ? (
              scope === 'code' ? (
                'Revisar Excel'
              ) : (
                'Sin definir'
              )
            ) : (
              <>
                {formatter.format(quantity)} <small>{unitLabel(units)}</small>
              </>
            )}
          </strong>
        </div>
        <button
          className="text-button"
          aria-label={scope === 'component' ? 'Editar mínimo general' : `Editar mínimo de ${label}`}
          disabled={save.isPending || draft !== null}
          onClick={() => {
            save.reset();
            setMessage('');
            setDraft(editFor(scope, id, quantity, version));
          }}
        >
          <Pencil size={14} /> Editar
        </button>
      </div>
    );
  }
  function disclosure(variantId: string | null) {
    const items = data!.items.filter((i) => i.variant_id === variantId);
    const id = variantId ?? 'component';
    const special = items.filter((i) => i.source === 'override').length;
    return (
      <details
        className="cw-frequency-codes"
        open={opened.has(id)}
        onToggle={(event) => {
          const open = event.currentTarget.open;
          setOpened((previous) => {
            if (previous.has(id) === open) return previous;
            const next = new Set(previous);
            if (open) next.add(id);
            else next.delete(id);
            return next;
          });
        }}
      >
        <summary>
          <span>
            {items.length} {items.length === 1 ? 'código' : 'códigos'}
          </span>
          {special > 0 && (
            <span className="cw-specific">
              {special} {special === 1 ? 'excepción' : 'excepciones'}
            </span>
          )}
        </summary>
        {opened.has(id) &&
          items.map((item) => (
            <article className="cw-frequency-code" key={item.code}>
              <div className="cw-frequency-code-info">
                <strong>{item.code}</strong>
                {!item.is_active && <span className="cw-tag cw-out-of-use">Fuera de uso</span>}
                <p className="cw-caption">{item.description}</p>
                <div className="cw-origin-line">
                  <span className={`cw-caption ${item.source === 'override' ? 'cw-specific' : ''}`}>
                    {item.source === 'override'
                      ? 'Propia del código'
                      : item.source === 'variant'
                        ? 'De la variante'
                        : item.source === 'component'
                          ? 'General del componente'
                          : item.source === 'conflict'
                            ? 'Revisar Excel'
                            : item.source === 'default'
                              ? 'Valor por defecto'
                              : 'Excel'}
                  </span>
                  {item.source === 'override' && (
                    <button
                      className="text-button"
                      disabled={blocked('code', item.code)}
                      onClick={() => restore(editFor('code', item.code, item.quantity))}
                    >
                      {item.inherited_source === 'variant'
                        ? 'Usar variante'
                        : item.inherited_source === 'component'
                          ? 'Usar general'
                          : 'Usar dato de Excel'}
                    </button>
                  )}
                </div>
              </div>
              <div className="cw-frequency-code-value">
                {value('code', item.code, item.code, item.quantity, item.units)}
              </div>
            </article>
          ))}
      </details>
    );
  }
  return (
    <section className="cw-consumption-card cw-minimum-card" aria-labelledby="minimum-change-title">
      <header className="cw-consumption-head">
        <div>
          <h3 id="minimum-change-title">Cantidad mínima para reconocer un cambio</h3>
          <p className="cw-caption">Las salidas menores se conservan como consumo.</p>
        </div>
      </header>
      {settings.error && <ErrorBox error={settings.error} retry={() => void settings.refetch()} />}
      {settings.isPending ? (
        <p role="status">Cargando mínimos…</p>
      ) : (
        data && (
          <div className="cw-frequencies">
            <section className="cw-frequency-base">
              <div>
                <h3>Mínimo general</h3>
                <span className="cw-caption">{component}</span>
                {data.general.own && (
                  <button
                    className="text-button"
                    disabled={blocked('component', 'component')}
                    onClick={() =>
                      restore(editFor('component', 'component', data.general.quantity))
                    }
                  >
                    Usar dato de Excel
                  </button>
                )}
              </div>
              {value(
                'component',
                'component',
                'Mínimo general',
                data.general.quantity,
                data.general.units,
              )}
            </section>
            {data.variants.length > 0 && (
              <>
                <div className="cw-section-heading">
                  <h3>Por variante</h3>
                  <span className="cw-caption">{data.variants.length} variantes</span>
                </div>
                <div className="cw-frequency-grid">
                  {data.variants.map((variant) => (
                    <section className="cw-frequency-card" key={variant.id}>
                      <header>
                        <h3>{variant.name}</h3>
                      </header>
                      <div className="cw-frequency-card-main">
                        {value(
                          'variant',
                          variant.id,
                          variant.name,
                          variant.quantity,
                          variant.units,
                          variant.version,
                        )}
                        <div className="cw-origin-line">
                          <span className={`cw-caption ${variant.own ? 'cw-specific' : ''}`}>
                            {variant.own
                              ? 'Propia de esta variante'
                              : variant.source === 'component'
                                ? 'General del componente'
                                : 'Excel'}
                          </span>
                          {variant.own && (
                            <button
                              className="text-button"
                              disabled={blocked('variant', variant.id)}
                              onClick={() =>
                                restore(
                                  editFor('variant', variant.id, variant.quantity, variant.version),
                                )
                              }
                            >
                              Usar general
                            </button>
                          )}
                        </div>
                      </div>
                      {disclosure(variant.id)}
                    </section>
                  ))}
                </div>
              </>
            )}
            {(data.variants.length === 0 || data.items.some((i) => !i.variant_id)) && (
              <section className="cw-frequency-card cw-frequency-direct">
                <header>
                  <h3>{data.variants.length ? 'Sin variante' : 'Códigos'}</h3>
                </header>
                {disclosure(null)}
              </section>
            )}
            <p className="cw-caption">Se usa la unidad de cada salida ERP, sin conversiones.</p>
            {message && (
              <p role="status" className="cw-caption">
                {message}
              </p>
            )}
          </div>
        )
      )}
    </section>
  );
}
