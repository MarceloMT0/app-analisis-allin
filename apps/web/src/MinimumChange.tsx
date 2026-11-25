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

type MinimumScope = { component: string; system: string };

function editMinimum(settings: Settings): Draft {
  return {
    quantity: String(settings.general.quantity),
    version: settings.settings_version,
    batch: settings.batch_key,
  };
}

function writeMinimum(scope: MinimumScope, edit: Draft & { restore?: boolean }) {
  return workspaceApi<Settings>('/cantidades-minimas', {
    method: 'PUT',
    body: JSON.stringify({
      ...scope,
      scope: 'component',
      quantity: edit.restore ? null : edit.quantity,
      expected_version: edit.version,
      expected_batch_key: edit.batch,
    }),
  });
}

function useMinimumChange({ component, system }: MinimumScope) {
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
  const save = useMutation({
    onMutate: () => client.cancelQueries({ queryKey: key }),
    mutationFn: (edit: Draft & { restore?: boolean }) => writeMinimum({ component, system }, edit),
    onSuccess: (next) => {
      client.setQueryData(key, next);
      void client.invalidateQueries({ queryKey: ['components-history'] });
      releaseDraft();
      setDraft(null);
      setMessage('Guardado. Tras el recálculo, pulsa Actualizar datos en Ficha.');
    },
  });

  function begin(value: Settings) {
    setDraft(editMinimum(value));
    setMessage('');
    save.reset();
  }
  function cancel() {
    releaseDraft();
    setDraft(null);
    save.reset();
  }
  function restore(value: Settings) {
    setMessage('');
    save.mutate({ ...editMinimum(value), restore: true });
  }

  return { settings, save, draft, setDraft, begin, cancel, restore, message };
}

type MinimumEditor = ReturnType<typeof useMinimumChange>;

function MinimumEditForm({
  draft,
  unit,
  editor,
}: {
  draft: Draft;
  unit: string;
  editor: MinimumEditor;
}) {
  const { save, setDraft, cancel } = editor;
  return (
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
        <button type="button" className="text-button" disabled={save.isPending} onClick={cancel}>
          Cancelar
        </button>
      </div>
    </form>
  );
}

const minimumSources = {
  component: 'Configurado en Allin.',
  excel: 'Tomado del Maestro.',
  default: 'Valor por defecto.',
};

function minimumImportedExplanation(quantities: number[]) {
  if (!quantities.length) return 'Si el Maestro no tiene un mínimo válido, se usa 1.';
  if (quantities.length === 1) return '';
  return `El Maestro registra ${quantities.map((value) => formatter.format(value)).join(', ')}. Al usar el Maestro se toma el mayor.`;
}

function MinimumSource({
  data,
  writable,
  busy,
  restore,
}: {
  data: Settings;
  writable: boolean;
  busy: boolean;
  restore: () => void;
}) {
  const { general, imported_quantities: quantities } = data;
  const source = general.own ? 'component' : general.source === 'excel' ? 'excel' : 'default';
  return (
    <details className="cw-minimum-details">
      <summary>
        Origen del mínimo <ChevronRight size={16} aria-hidden="true" />
      </summary>
      <p className="cw-caption">Se aplica a todos los códigos del componente.</p>
      <p className="cw-caption">
        {minimumSources[source]} {minimumImportedExplanation(quantities)}
      </p>
      {general.own && writable && (
        <button className="text-button" disabled={busy} onClick={restore}>
          {quantities.length ? 'Usar mínimo del Maestro' : 'Usar mínimo por defecto'}
        </button>
      )}
    </details>
  );
}

function MinimumQuantity({
  quantity,
  units,
  draft,
}: {
  quantity: number;
  units: string[];
  draft: Draft | null;
}) {
  return (
    <>
      {!draft && (
        <strong className="cw-output-value">
          {formatter.format(quantity)} <small>{units.length === 1 ? units[0] : 'por salida'}</small>
        </strong>
      )}
      <p className="cw-output-explanation">Por debajo del mínimo, la salida queda como consumo.</p>
      {units.length > 1 && (
        <p className="cw-output-context">En la unidad de cada salida ({units.join(', ')}).</p>
      )}
    </>
  );
}

function MinimumDetails({
  data,
  editor,
  writable,
}: {
  data: Settings;
  editor: MinimumEditor;
  writable: boolean;
}) {
  const { draft, message, save, restore } = editor;
  const units = data.general.units ?? [];
  return (
    <>
      <MinimumQuantity quantity={data.general.quantity} units={units} draft={draft} />
      {draft && (
        <MinimumEditForm
          draft={draft}
          unit={units.length === 1 ? units[0] : 'unidad ERP'}
          editor={editor}
        />
      )}
      {save.error && <ErrorBox error={save.error} />}
      {message && (
        <p role="status" className="cw-caption">
          {message}
        </p>
      )}
      <MinimumSource
        data={data}
        writable={writable}
        busy={save.isPending || draft !== null}
        restore={() => restore(data)}
      />
    </>
  );
}

export function MinimumChange(scope: MinimumScope) {
  const editor = useMinimumChange(scope);
  const { settings, draft, begin, save } = editor;
  const data = settings.data;
  const writable = canWrite();
  return (
    <section className="cw-output-rule" aria-labelledby="minimum-change-title">
      <header className="cw-output-rule-head">
        <h3 id="minimum-change-title">Mínimo para reconocer un cambio</h3>
        {data && !draft && writable && (
          <button
            className="text-button"
            aria-label="Editar mínimo"
            disabled={save.isPending}
            onClick={() => begin(data)}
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
      {data && <MinimumDetails data={data} editor={editor} writable={writable} />}
    </section>
  );
}
