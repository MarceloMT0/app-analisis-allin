import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { appApi } from './api';
import { Empty, ErrorBox, Modal } from './ui';
import type { ComponentVariant, KeywordSuggestion, KeywordSuggestions } from './technicalApi';

export function VariantKeywordsDialog({
  variant,
  onClose,
  onCode,
  onAssociate,
}: {
  variant: ComponentVariant;
  onClose: () => void;
  onCode: (code: string) => void;
  onAssociate: (item: KeywordSuggestion, batchKey: string) => Promise<unknown>;
}) {
  const client = useQueryClient();
  const [saved, setSaved] = useState({
    patterns: variant.keywords ?? [],
    version: variant.keyword_version ?? null,
  });
  const [text, setText] = useState(saved.patterns.join('\n'));
  const [offset, setOffset] = useState(0);
  const patterns = text
    .split('\n')
    .map((p) => p.trim())
    .filter(Boolean);
  const snapshot = JSON.stringify(patterns);
  const [request, setRequest] = useState(snapshot);
  const valid = patterns.length <= 20 && patterns.every((p) => p.length <= 200);
  const dirty = snapshot !== JSON.stringify(saved.patterns);
  useEffect(() => {
    setOffset(0);
    const timer = window.setTimeout(() => setRequest(snapshot), 300);
    return () => window.clearTimeout(timer);
  }, [snapshot]);
  const base = `/preventivos/componentes/compatibilidades/variantes/${variant.id}`;
  const preview = useQuery({
    queryKey: ['variant-keyword-suggestions', variant.id, request, offset, saved.version],
    queryFn: ({ signal }) =>
      appApi<KeywordSuggestions>(`${base}/sugerencias?offset=${offset}`, {
        method: 'POST',
        body: JSON.stringify({ patterns: JSON.parse(request) }),
        signal,
      }),
    enabled: valid && snapshot === request,
    retry: false,
  });
  const current = valid && snapshot === request && preview.isSuccess && !preview.isFetching;
  const save = useMutation({
    mutationFn: () =>
      appApi<{ patterns: string[]; version: number | null }>(`${base}/palabras-clave`, {
        method: 'PUT',
        body: JSON.stringify({ patterns, expected_version: saved.version }),
      }),
    onSuccess: (value) => {
      setSaved(value);
      setText(value.patterns.join('\n'));
      void client.invalidateQueries({ queryKey: ['compatibility'] });
      void client.invalidateQueries({ queryKey: ['components-history'] });
    },
  });
  const associate = useMutation({
    mutationFn: (item: KeywordSuggestion) => onAssociate(item, preview.data!.batch_key),
    onSuccess: () => {
      setOffset(0);
      void client.invalidateQueries({ queryKey: ['variant-keyword-suggestions'] });
    },
  });
  const busy = save.isPending || associate.isPending;
  const stale = current && preview.data.keyword_version !== saved.version;
  return (
    <Modal
      title="Palabras clave"
      description={`${variant.component} · ${variant.name}`}
      open
      wide
      layer={1}
      onClose={onClose}
      busy={busy}
    >
      <div className="cw-form cw-keywords">
        <label>
          Buscar en descripciones
          <textarea
            aria-label="Palabras clave"
            rows={3}
            maxLength={4020}
            placeholder="*10*w*40*"
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
        </label>
        <small className="cw-caption">
          Una búsqueda por línea · * cualquier texto · ? un carácter
        </small>
        <div className="cw-keyword-save">
          <span className="cw-caption">{dirty ? 'Cambios sin guardar' : 'Guardado'}</span>
          <button
            className="button primary"
            disabled={!dirty || !current || busy}
            onClick={() => save.mutate()}
          >
            {save.isPending ? 'Guardando…' : 'Guardar palabras clave'}
          </button>
        </div>
        {!valid && <p role="alert">Usa hasta 20 búsquedas de 200 caracteres.</p>}
        {save.error && <ErrorBox error={save.error} />}
        {preview.error && <ErrorBox error={preview.error} retry={() => void preview.refetch()} />}
        {associate.error && <ErrorBox error={associate.error} />}
        {stale && (
          <p role="alert">Las palabras clave cambiaron. Cierra y vuelve a abrir esta ventana.</p>
        )}
        <div className="cw-section-heading">
          <h3>Posibles códigos {current ? `(${preview.data.total})` : ''}</h3>
        </div>
        {valid && !current && !preview.error && <p role="status">Buscando coincidencias…</p>}
        {current && (
          <>
            {!preview.data.total && (
              <Empty title={patterns.length ? 'Sin coincidencias' : 'Añade una palabra clave'} />
            )}
            {preview.data.items.map((item) => (
              <article className="cw-suggestion" key={item.code}>
                <div className="cw-suggestion-main">
                  <button
                    className="text-button"
                    onClick={() => {
                      onClose();
                      onCode(item.code);
                    }}
                  >
                    {item.code}
                  </button>
                  <span>{item.description}</span>
                  <small>{item.matches.map((m) => `${m.source}: ${m.pattern}`).join(' · ')}</small>
                  {!!item.also_variants.length && (
                    <small className="technical-warning">
                      También coincide con {item.also_variants.map((v) => v.name).join(', ')}
                    </small>
                  )}
                  {item.policy_version !== null && (
                    <small className="technical-warning">
                      Tiene una regla anterior; se sustituirá por el uso compartido.
                    </small>
                  )}
                </div>
                <button
                  className="button secondary"
                  disabled={dirty || stale || busy}
                  aria-label={`Asociar ${item.code} a ${variant.name}`}
                  onClick={() => associate.mutate(item)}
                >
                  Asociar
                </button>
              </article>
            ))}
            {preview.data.total > 25 && (
              <div className="technical-actions">
                <button
                  className="button secondary"
                  disabled={!offset || busy}
                  onClick={() => setOffset(Math.max(0, offset - 25))}
                >
                  Anterior
                </button>
                <span>
                  {offset + 1}–{Math.min(offset + 25, preview.data.total)} de {preview.data.total}
                </span>
                <button
                  className="button secondary"
                  disabled={offset + 25 >= preview.data.total || busy}
                  onClick={() => setOffset(offset + 25)}
                >
                  Siguiente
                </button>
              </div>
            )}
          </>
        )}
        {current && preview.data.total > 0 && (
          <small className="cw-caption">
            Al asociar, el código usará la compatibilidad de esta variante.
          </small>
        )}
      </div>
    </Modal>
  );
}
