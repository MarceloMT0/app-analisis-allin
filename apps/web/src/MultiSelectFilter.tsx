import { useEffect, useId, useRef, useState, type FocusEvent, type RefObject } from 'react';
import { ChevronDown, Search } from 'lucide-react';
import { filterLabel, toggleFilterSelection, type FilterOption } from './listControls';
import { textSearch, searchHint } from './textSearch';

export type { FilterOption };

type MultiSelectProps = {
  label: string;
  ariaLabel?: string;
  emptyLabel: string;
  options: FilterOption[];
  selected: string[];
  onChange: (values: string[]) => void;
};

function useFilterPopover() {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    const outside = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener('pointerdown', outside);
    return () => document.removeEventListener('pointerdown', outside);
  }, [open]);
  return { open, setOpen, root, trigger };
}

function closeAfterFilterBlur(
  event: FocusEvent<HTMLDivElement>,
  root: RefObject<HTMLDivElement | null>,
  close: () => void,
) {
  if (event.relatedTarget) {
    if (!event.currentTarget.contains(event.relatedTarget)) close();
    return;
  }
  // A label click can temporarily blur the trigger before its checkbox receives focus.
  requestAnimationFrame(() => {
    if (root.current && !root.current.contains(document.activeElement)) close();
  });
}

function FilterOptionRow({
  option,
  checked,
  onToggle,
}: {
  option: FilterOption;
  checked: boolean;
  onToggle: () => void;
}) {
  return (
    <label
      className="multi-option-row"
      onPointerDown={(event) => {
        // Keep focus inside the menu when the user clicks the text or row padding.
        if ((event.target as HTMLElement).tagName !== 'INPUT') event.preventDefault();
      }}
    >
      <input type="checkbox" checked={checked} onChange={onToggle} />
      <span>{option.label}</span>
    </label>
  );
}

function FilterChoices({
  id,
  label,
  options,
  selected,
  onChange,
}: Pick<MultiSelectProps, 'label' | 'options' | 'selected' | 'onChange'> & { id: string }) {
  const [search, setSearch] = useState('');
  const matches = textSearch(search, { words: true, ignoreAccents: true });
  const visibleOptions = options.filter((option) => matches(option.label));
  return (
    <div className="multi-options" id={id} role="group" aria-label={'Opciones de ' + label}>
      <div className="multi-search-field">
        <Search size={16} aria-hidden="true" />
        <input
          className="multi-search"
          type="search"
          title={searchHint}
          aria-label={'Buscar opciones de ' + label}
          placeholder="Buscar por nombre…"
          autoComplete="off"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
      </div>
      <div className="multi-option-list">
        {visibleOptions.map((option) => (
          <FilterOptionRow
            key={option.value}
            option={option}
            checked={selected.includes(option.value)}
            onToggle={() => onChange(toggleFilterSelection(selected, option.value))}
          />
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
  );
}

export function MultiSelectFilter({
  label,
  ariaLabel,
  emptyLabel,
  options,
  selected,
  onChange,
}: MultiSelectProps) {
  const { open, setOpen, root, trigger } = useFilterPopover();
  const id = useId();
  const selection = selected.length
    ? selected.map((value) => filterLabel(options, value) || value).join(', ')
    : emptyLabel;
  return (
    <div
      className="multi-filter"
      ref={root}
      onBlur={(event) => closeAfterFilterBlur(event, root, () => setOpen(false))}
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
        onClick={() => setOpen(!open)}
      >
        <span id={id + '-value'} title={selection}>
          {selection}
        </span>
        <ChevronDown size={16} />
      </button>
      {open && (
        <FilterChoices
          id={id + '-options'}
          label={label}
          options={options}
          selected={selected}
          onChange={onChange}
        />
      )}
    </div>
  );
}
