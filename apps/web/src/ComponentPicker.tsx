import { useEffect, useId, useMemo, useRef, useState } from 'react';
import { Check, ChevronDown, LoaderCircle, Plus, Search } from 'lucide-react';
import { searchHint, textSearch } from './textSearch';
import './styles/component-picker.css';

export function ComponentPicker({
  value,
  options,
  loading,
  error,
  disabled,
  onChange,
  onOpen,
  retry,
}: {
  value: string;
  options: string[];
  loading: boolean;
  error: Error | null;
  disabled?: boolean;
  onChange: (value: string) => void;
  onOpen?: () => void;
  retry: () => void;
}) {
  const id = useId();
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [active, setActive] = useState(0);
  const [limit, setLimit] = useState(40);
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState('');
  const filtered = useMemo(() => {
    const matches = textSearch(query, { words: true, ignoreAccents: true });
    const exact = query.trim().toUpperCase();
    return [...new Set(options)]
      .filter(matches)
      .sort(
        (a, b) =>
          Number(b === exact) - Number(a === exact) ||
          (!exact ? Number(b === value) - Number(a === value) : 0) ||
          a.localeCompare(b, 'es'),
      );
  }, [options, query, value]);
  const visible = filtered.slice(0, limit);
  const selected = Math.min(active, visible.length - 1);
  function close(focus = false) {
    setOpen(false);
    setCreating(false);
    if (focus) trigger.current?.focus();
  }
  function choose(name: string) {
    onChange(name);
    close(true);
  }
  useEffect(() => {
    if (!open) return;
    const outside = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) close();
    };
    document.addEventListener('pointerdown', outside);
    return () => document.removeEventListener('pointerdown', outside);
  }, [open]);
  useEffect(() => {
    if (open && selected >= 0)
      document.getElementById(`${id}-${selected}`)?.scrollIntoView({ block: 'nearest' });
  }, [open, selected, id]);
  return (
    <div
      className="component-picker"
      ref={root}
      onBlur={(event) => {
        if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) close();
      }}
      onKeyDown={(event) => {
        if (open && event.key === 'Escape') {
          event.preventDefault();
          event.stopPropagation();
          close(true);
        }
      }}
    >
      <span id={`${id}-label`}>Componente controlado</span>
      <button
        type="button"
        ref={trigger}
        className="component-picker-trigger"
        disabled={disabled}
        aria-labelledby={`${id}-label`}
        aria-describedby={`${id}-value`}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={`${id}-options`}
        onClick={() => {
          if (open) {
            close();
            return;
          }
          setQuery('');
          setActive(0);
          setLimit(40);
          setCreating(false);
          setOpen(true);
          onOpen?.();
        }}
      >
        <span id={`${id}-value`}>{value || 'Seleccionar componente'}</span>
        <ChevronDown size={17} />
      </button>
      {open && (
        <div className="component-picker-popover">
          {creating ? (
            <div className="component-picker-create">
              <label>
                Nombre del nuevo componente
                <input
                  autoFocus
                  value={name}
                  onChange={(event) => setName(event.target.value.toUpperCase())}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' && name.trim()) {
                      event.preventDefault();
                      choose(name.trim());
                    }
                  }}
                />
              </label>
              <p>Se asignará al guardar el código.</p>
              <div>
                <button type="button" className="text-button" onClick={() => setCreating(false)}>
                  Volver a buscar
                </button>
                <button
                  type="button"
                  className="button primary"
                  disabled={!name.trim()}
                  onClick={() => choose(name.trim())}
                >
                  Usar nombre
                </button>
              </div>
            </div>
          ) : (
            <>
              <div className="component-picker-search">
                <Search size={17} aria-hidden="true" />
                <input
                  autoFocus
                  role="combobox"
                  aria-label="Buscar componente controlado"
                  aria-autocomplete="list"
                  aria-expanded="true"
                  aria-controls={`${id}-options`}
                  aria-activedescendant={selected >= 0 ? `${id}-${selected}` : undefined}
                  placeholder="Buscar por palabras o con *…"
                  title={searchHint}
                  value={query}
                  onChange={(event) => {
                    setQuery(event.target.value);
                    setActive(0);
                    setLimit(40);
                  }}
                  onKeyDown={(event) => {
                    if (['ArrowDown', 'ArrowUp'].includes(event.key)) {
                      event.preventDefault();
                      setActive(
                        Math.max(
                          0,
                          Math.min(
                            visible.length - 1,
                            selected + (event.key === 'ArrowDown' ? 1 : -1),
                          ),
                        ),
                      );
                    } else if (event.key === 'Enter') {
                      event.preventDefault();
                      if (selected >= 0) choose(visible[selected]);
                    }
                  }}
                />
              </div>
              {loading && (
                <div className="component-picker-message" role="status">
                  <LoaderCircle size={16} /> Cargando componentes…
                </div>
              )}
              {error && (
                <div className="component-picker-message" role="alert">
                  <span>No se pudo cargar el catálogo.</span>
                  <button type="button" className="text-button" onClick={retry}>
                    Reintentar
                  </button>
                </div>
              )}
              <div
                className="component-picker-options"
                id={`${id}-options`}
                role="listbox"
                aria-label="Componentes disponibles"
              >
                {visible.map((option, index) => (
                  <button
                    type="button"
                    role="option"
                    aria-selected={option === value}
                    id={`${id}-${index}`}
                    key={option}
                    tabIndex={-1}
                    className={selected === index ? 'is-active' : ''}
                    onPointerMove={() => setActive(index)}
                    onMouseDown={(event) => event.preventDefault()}
                    onClick={() => choose(option)}
                  >
                    <span>{option}</span>
                    {option === value && <Check size={16} />}
                  </button>
                ))}
              </div>
              {!loading && !error && !filtered.length && (
                <p className="component-picker-message">
                  Sin coincidencias. Prueba otras palabras o usa *.
                </p>
              )}
              <footer>
                <span>
                  {visible.length} de {filtered.length} componentes
                </span>
                {visible.length < filtered.length && (
                  <button
                    type="button"
                    className="text-button"
                    onClick={() => setLimit((value) => value + 40)}
                  >
                    Mostrar más
                  </button>
                )}
                <button
                  type="button"
                  className="text-button"
                  onClick={() => {
                    setName(query.includes('*') ? '' : query.toUpperCase());
                    setCreating(true);
                  }}
                >
                  <Plus size={15} /> Nuevo componente
                </button>
              </footer>
            </>
          )}
        </div>
      )}
    </div>
  );
}
