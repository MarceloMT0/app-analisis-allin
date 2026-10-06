import { useEffect, useId, useRef, useState } from 'react';
import { ChevronDown, Search } from 'lucide-react';

const normalizeName = (value: string) =>
  value
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLocaleLowerCase('es');

export interface FilterOption {
  value: string;
  label: string;
}

export function MultiSelectFilter({
  label,
  ariaLabel,
  emptyLabel,
  options,
  selected,
  onChange,
}: {
  label: string;
  ariaLabel?: string;
  emptyLabel: string;
  options: FilterOption[];
  selected: string[];
  onChange: (values: string[]) => void;
}) {
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState('');
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const id = useId();
  useEffect(() => {
    if (!open) return;
    const outside = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener('pointerdown', outside);
    return () => document.removeEventListener('pointerdown', outside);
  }, [open]);
  const selection = selected.length
    ? selected
        .map((value) => options.find((option) => option.value === value)?.label || value)
        .join(', ')
    : emptyLabel;
  const terms = normalizeName(search).trim().split(/\s+/).filter(Boolean);
  const visibleOptions = options.filter((option) =>
    terms.every((term) => normalizeName(option.label).includes(term)),
  );
  return (
    <div
      className="multi-filter"
      ref={root}
      onBlur={(event) => {
        if (event.relatedTarget) {
          if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false);
        } else {
          // A label click can temporarily blur the trigger before its checkbox receives focus.
          requestAnimationFrame(() => {
            if (root.current && !root.current.contains(document.activeElement)) setOpen(false);
          });
        }
      }}
      onKeyDown={(event) => {
        if (event.key === 'Escape' && open) {
          event.preventDefault();
          event.stopPropagation();
          setOpen(false);
          trigger.current?.focus();
        }
      }}
    >
      <span className="filter-label" id={id + '-label'}>
        {label}
      </span>
      <button
        type="button"
        className={'multi-trigger' + (selected.length ? ' has-selection' : '')}
        ref={trigger}
        aria-label={ariaLabel}
        aria-labelledby={ariaLabel ? undefined : id + '-label'}
        aria-describedby={id + '-value'}
        aria-expanded={open}
        aria-controls={id + '-options'}
        onClick={() => {
          setSearch('');
          setOpen(!open);
        }}
      >
        <span id={id + '-value'} title={selection}>
          {selection}
        </span>
        <ChevronDown size={16} />
      </button>
      {open && (
        <div
          className="multi-options"
          id={id + '-options'}
          role="group"
          aria-label={'Opciones de ' + label}
        >
          <div className="multi-search-field">
            <Search size={16} aria-hidden="true" />
            <input
              className="multi-search"
              type="search"
              aria-label={'Buscar opciones de ' + label}
              placeholder="Buscar por nombre…"
              autoComplete="off"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </div>
          <div className="multi-option-list">
            {visibleOptions.map((option) => (
              <label
                key={option.value}
                className="multi-option-row"
                onPointerDown={(event) => {
                  // Keep focus inside the menu when the user clicks the text or row padding.
                  if ((event.target as HTMLElement).tagName !== 'INPUT') event.preventDefault();
                }}
              >
                <input
                  type="checkbox"
                  checked={selected.includes(option.value)}
                  onChange={() =>
                    onChange(
                      selected.includes(option.value)
                        ? selected.filter((value) => value !== option.value)
                        : [...selected, option.value].sort(),
                    )
                  }
                />
                <span>{option.label}</span>
              </label>
            ))}
            {!visibleOptions.length && (
              <p>{options.length ? 'Sin coincidencias' : 'Sin opciones disponibles'}</p>
            )}
          </div>
          <button
            type="button"
            className="text-button"
            disabled={!selected.length}
            onClick={() => onChange([])}
          >
            Quitar selección
          </button>
        </div>
      )}
    </div>
  );
}
