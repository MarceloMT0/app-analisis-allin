import { useEffect, useId, useMemo, useRef, useState } from 'react';
import { Check, ChevronDown, Search } from 'lucide-react';
import { searchHint, textSearch } from './textSearch';
import './styles/intervention-picker.css';

type Option = { value: string; label: string; detail?: string };

/** Exact selection with searchable labels; input text is never saved as an identity. */
export function InterventionPicker({
  label,
  value,
  options,
  onChange,
  placeholder = 'Seleccionar',
  disabled = false,
  required = false,
}: {
  label: string;
  value: string;
  options: Option[];
  onChange: (value: string) => void;
  placeholder?: string;
  disabled?: boolean;
  required?: boolean;
}) {
  const id = useId(),
    root = useRef<HTMLDivElement>(null),
    trigger = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false),
    [query, setQuery] = useState(''),
    [active, setActive] = useState(0),
    [limit, setLimit] = useState(50);
  const matches = useMemo(() => textSearch(query, { words: true, ignoreAccents: true }), [query]);
  const filtered = useMemo(() => {
    const exact = query.trim().toLocaleUpperCase('es');
    const exactOption = (option: Option) =>
      option.value.toLocaleUpperCase('es') === exact ||
      option.label.toLocaleUpperCase('es') === exact;
    return options
      .filter((option) => matches(`${option.label} ${option.detail || ''} ${option.value}`))
      .sort((a, b) => Number(exactOption(b)) - Number(exactOption(a)));
  }, [options, matches, query]);
  const visible = filtered.slice(0, limit),
    index = Math.min(active, visible.length - 1);
  const selection = options.find((option) => option.value === value);
  function close(focus = false) {
    setOpen(false);
    if (focus) trigger.current?.focus();
  }
  function start(text = '') {
    setQuery(text);
    setActive(0);
    setLimit(50);
    setOpen(true);
  }
  function choose(option: Option) {
    onChange(option.value);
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
    if (open && index >= 0)
      document.getElementById(`${id}-${index}`)?.scrollIntoView({ block: 'nearest' });
  }, [id, open, index]);
  return (
    <div
      className="intervention-picker"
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
      <span className="filter-label" id={id + '-label'}>
        <span>
          {label}
          {required && <span className="intervention-required" aria-hidden="true" />}
        </span>
      </span>
      <button
        type="button"
        role="combobox"
        ref={trigger}
        aria-labelledby={id + '-label'}
        aria-describedby={id + '-value'}
        aria-required={required}
        aria-expanded={open}
        aria-haspopup="listbox"
        aria-controls={id + '-list'}
        disabled={disabled}
        className="intervention-picker-trigger"
        onClick={() => (open ? close() : start())}
        onKeyDown={(event) => {
          if (['ArrowDown', 'ArrowUp'].includes(event.key)) {
            event.preventDefault();
            start();
          } else if (
            event.key.length === 1 &&
            event.key !== ' ' &&
            !event.ctrlKey &&
            !event.metaKey &&
            !event.altKey
          ) {
            event.preventDefault();
            start(event.key);
          }
        }}
      >
        <span id={id + '-value'}>
          <strong>{selection?.label || (value ? 'Selección no disponible' : placeholder)}</strong>
          {selection?.detail && <small>{selection.detail}</small>}
        </span>
        <ChevronDown size={17} aria-hidden="true" />
      </button>
      {open && (
        <div className="intervention-picker-popover">
          <div className="intervention-picker-search">
            <Search size={17} aria-hidden="true" />
            <input
              autoFocus
              aria-label={'Buscar ' + label.toLocaleLowerCase('es')}
              title={searchHint}
              placeholder="Escribe para buscar…"
              value={query}
              aria-controls={id + '-list'}
              aria-activedescendant={index >= 0 ? `${id}-${index}` : undefined}
              role="combobox"
              aria-expanded="true"
              aria-autocomplete="list"
              onChange={(event) => {
                setQuery(event.target.value);
                setActive(0);
                setLimit(50);
              }}
              onKeyDown={(event) => {
                if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
                  event.preventDefault();
                  setActive(
                    Math.max(
                      0,
                      Math.min(visible.length - 1, index + (event.key === 'ArrowDown' ? 1 : -1)),
                    ),
                  );
                }
                if (event.key === 'Home' || event.key === 'End') {
                  event.preventDefault();
                  setActive(event.key === 'Home' ? 0 : Math.max(0, visible.length - 1));
                }
                if (event.key === 'Enter') {
                  event.preventDefault();
                  if (index >= 0) choose(visible[index]);
                }
              }}
            />
          </div>
          <div role="listbox" id={id + '-list'} aria-label={label}>
            {visible.map((option, i) => (
              <button
                type="button"
                role="option"
                tabIndex={-1}
                id={`${id}-${i}`}
                key={option.value}
                className={i === index ? 'active' : ''}
                aria-selected={value === option.value}
                onMouseMove={() => setActive(i)}
                onClick={() => choose(option)}
              >
                <span>
                  <strong>{option.label}</strong>
                  {option.detail && <small>{option.detail}</small>}
                </span>
                {value === option.value && <Check size={16} aria-hidden="true" />}
              </button>
            ))}
          </div>
          {!visible.length && <p className="muted">Sin coincidencias.</p>}
          {filtered.length > limit && (
            <button type="button" className="text-button" onClick={() => setLimit(limit + 50)}>
              Mostrar más ({filtered.length - limit})
            </button>
          )}
        </div>
      )}
    </div>
  );
}
