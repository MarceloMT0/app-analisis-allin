import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ChevronRight, Pencil } from 'lucide-react';
import { workspaceApi } from './componentWorkspaceApi';
import { useDraft } from './NavigationGuard';
import { canWrite } from './session';
import { ErrorBox } from './ui';

const formatter = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 6 });
type Settings = {
  batch_key: string;
  general: {
    quantity: number;
    source: 'excel' | 'default' | 'component';
    own: boolean;
    units: string[];
  };
  imported_quantities: number[];
  settings_version: number | null;
};
type Draft = { quantity: string; version: number | null; batch: string };

export function MinimumChange({ component, system }: { component: string; system: string }) {
  const client = useQueryClient();
  const key = ['component-minimum-quantities', component, system];
  const [draft, setDraft] = useState<Draft | null>(null);
  const [message, setMessage] = useState('');
  const releaseDraft = useDraft(draft !== null);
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
    mutationFn: (edit: Draft & { restore?: boolean }) =>
      workspaceApi<Settings>('/cantidades-minimas', {
        method: 'PUT',
        body: JSON.stringify({
          component,
          system,
          scope: 'component',
          quantity: edit.restore ? null : edit.quantity,
          expected_version: edit.version,
          expected_batch_key: edit.batch,
        }),
      }),
    onSuccess: (next) => {
      client.setQueryData(key, next);
      void client.invalidateQueries({ queryKey: ['components-history'] });
      releaseDraft();
      setDraft(null);
      setMessage('Guardado. Tras el recálculo, pulsa Actualizar datos en Ficha.');
    },
  });
  function editFor(current: Settings): Draft {
    return {
      quantity: String(current.general.quantity),
      version: current.settings_version,
      batch: current.batch_key,
    };
  }
  const writable = canWrite();
  const units = data?.general.units ?? [];
  const unit = units.length === 1 ? units[0] : 'unidad ERP';

  return (
    <section className="cw-output-rule" aria-labelledby="minimum-change-title">
      <header className="cw-output-rule-head">
        <h3 id="minimum-change-title">Mínimo para reconocer un cambio</h3>
        {data && !draft && writable && (
          <button
            className="text-button"
            aria-label="Editar mínimo"
            disabled={save.isPending}
            onClick={() => {
              setDraft(editFor(data));
              setMessage('');
              save.reset();
            }}
          >
            <Pencil size={15} aria-hidden="true" /> Editar
          </button>
        )}
      </header>
      {settings.isPending && (
        <p role="status" className="cw-caption">
          Cargando mínimo…
        </p>
      )}
      {settings.error && <ErrorBox error={settings.error} retry={() => void settings.refetch()} />}
      {data && (
        <>
          {!draft && (
            <strong className="cw-output-value">
              {formatter.format(data.general.quantity)}{' '}
              <small>{units.length === 1 ? unit : 'por salida'}</small>
            </strong>
          )}
          <p className="cw-output-explanation">
            Por debajo del mínimo, la salida queda como consumo.
          </p>
          {units.length > 1 && (
            <p className="cw-output-context">En la unidad de cada salida ({units.join(', ')}).</p>
          )}
          {draft && (
            <form
              className="cw-minimum-edit"
              data-navigation-form
              onSubmit={(event) => {
                event.preventDefault();
                save.mutate(draft);
              }}
            >
              <label>
                Cantidad mínima del componente
                <div className="cw-unit-input">
                  <input
                    autoFocus
                    type="number"
                    min="0.000001"
                    max="1000000"
                    step="0.000001"
                    required
                    disabled={save.isPending}
                    value={draft.quantity}
                    onChange={(event) => setDraft({ ...draft, quantity: event.target.value })}
                  />
                  <span>{unit}</span>
                </div>
              </label>
              <div className="cw-inline-actions">
                <button className="button primary" disabled={save.isPending}>
                  {save.isPending ? 'Guardando…' : 'Guardar mínimo'}
                </button>
                <button
                  type="button"
                  className="text-button"
                  disabled={save.isPending}
                  onClick={() => {
                    releaseDraft();
                    setDraft(null);
                    save.reset();
                  }}
                >
                  Cancelar
                </button>
              </div>
            </form>
          )}
          {save.error && <ErrorBox error={save.error} />}
          {message && (
            <p role="status" className="cw-caption">
              {message}
            </p>
          )}
          <details className="cw-minimum-details">
            <summary>
              Origen del mínimo <ChevronRight size={16} aria-hidden="true" />
            </summary>
            <p className="cw-caption">Se aplica a todos los códigos del componente.</p>
            <p className="cw-caption">
              {data.general.own
                ? 'Configurado en Allin.'
                : data.general.source === 'excel'
                  ? 'Tomado del Maestro.'
                  : 'Valor por defecto.'}{' '}
              {data.imported_quantities.length > 1
                ? `El Maestro registra ${data.imported_quantities.map((value) => formatter.format(value)).join(', ')}. Al usar el Maestro se toma el mayor.`
                : data.imported_quantities.length === 0
                  ? 'Si el Maestro no tiene un mínimo válido, se usa 1.'
                  : ''}
            </p>
            {data.general.own && writable && (
              <button
                className="text-button"
                disabled={save.isPending || draft !== null}
                onClick={() => {
                  setMessage('');
                  save.mutate({ ...editFor(data), restore: true });
                }}
              >
                {data.imported_quantities.length
                  ? 'Usar mínimo del Maestro'
                  : 'Usar mínimo por defecto'}
              </button>
            )}
          </details>
        </>
      )}
    </section>
  );
}
