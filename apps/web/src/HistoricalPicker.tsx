import { useEffect, useId, useRef, useState } from 'react';
import { Check, ChevronDown, Cog, Search } from 'lucide-react';
import { searchHint, textSearch } from './textSearch';

export type HistoricalIdentity = { component: string; system: string };
export const historicalIdentity = (item: HistoricalIdentity) =>
  JSON.stringify([item.component, item.system]);

export function HistoricalPicker({
  value,
  options,
  onChange,
  disabled,
  emptyLabel = 'Seleccionar componente',
  searchLabel = 'Buscar componente histórico',
}: {
  value: HistoricalIdentity;
  options: HistoricalIdentity[];
  onChange: (item: HistoricalIdentity) => void;
  disabled: boolean;
  emptyLabel?: string;
  searchLabel?: string;
}) {
  const [open, setOpen] = useState(false),
    [search, setSearch] = useState(''),
    [limit, setLimit] = useState(40),
    [active, setActive] = useState(0);
  const root = useRef<HTMLDivElement>(null),
    trigger = useRef<HTMLButtonElement>(null),
    id = useId();
  const matches = textSearch(search, { words: true, ignoreAccents: true });
  const filtered = options.filter((item) => matches(`${item.component} ${item.system}`));
  const visible = filtered.slice(0, limit),
    selected = Math.min(active, visible.length - 1);
  function close(focus = false) {
    setOpen(false);
    if (focus) trigger.current?.focus();
  }
  function choose(item: HistoricalIdentity) {
    onChange(item);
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
      className="history-picker"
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
      <span id={`${id}-label`} className="filter-label history-icon-label">
        <Cog size={16} aria-hidden="true" />
        Componente controlado
      </span>
      <button
        ref={trigger}
        type="button"
        className="history-picker-trigger"
        disabled={disabled}
        aria-labelledby={`${id}-label`}
        aria-describedby={`${id}-value`}
        aria-expanded={open}
        aria-haspopup="listbox"
        aria-controls={`${id}-options`}
        onClick={() => {
          if (open) close();
          else {
            setSearch('');
            setLimit(40);
            setActive(0);
            setOpen(true);
          }
        }}
      >
        <span id={`${id}-value`}>
          {value.component || emptyLabel}
          {value.component && <small>{value.system}</small>}
        </span>
        <ChevronDown size={18} />
      </button>
      {open && (
        <div className="history-picker-popover">
          <div className="history-picker-search">
            <Search size={17} />
            <input
              autoFocus
              role="combobox"
              aria-label={searchLabel}
              placeholder="Nombre o sistema…"
              title={searchHint}
              value={search}
              aria-expanded="true"
              aria-controls={`${id}-options`}
              aria-autocomplete="list"
              aria-activedescendant={selected >= 0 ? `${id}-${selected}` : undefined}
              onChange={(event) => {
                setSearch(event.target.value);
                setLimit(40);
                setActive(0);
              }}
              onKeyDown={(event) => {
                if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
                  event.preventDefault();
                  setActive(
                    Math.max(
                      0,
                      Math.min(visible.length - 1, selected + (event.key === 'ArrowDown' ? 1 : -1)),
                    ),
                  );
                }
                if (event.key === 'Enter') {
                  event.preventDefault();
                  if (selected >= 0) choose(visible[selected]);
                }
              }}
            />
          </div>
          <div id={`${id}-options`} role="listbox" aria-label={searchLabel}>
            {visible.map((item, index) => (
              <button
                type="button"
                role="option"
                tabIndex={-1}
                id={`${id}-${index}`}
                key={historicalIdentity(item)}
                aria-selected={historicalIdentity(item) === historicalIdentity(value)}
                className={selected === index ? 'active' : ''}
                onMouseMove={() => setActive(index)}
                onClick={() => choose(item)}
              >
                <span>
                  <strong>{item.component || emptyLabel}</strong>
                  <small>{item.system}</small>
                </span>
                {historicalIdentity(item) === historicalIdentity(value) && <Check size={17} />}
              </button>
            ))}
            {!visible.length && (
              <p className="history-picker-empty">No hay componentes para esta búsqueda.</p>
            )}
          </div>
          {filtered.length > limit && (
            <button className="text-button" onClick={() => setLimit(limit + 40)}>
              Mostrar más ({filtered.length - limit})
            </button>
          )}
        </div>
      )}
    </div>
  );
}
