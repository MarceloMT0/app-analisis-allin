import { useMemo } from 'react';
import { Check, ChevronDown } from 'lucide-react';
import { pickerInitialQuery } from './pickerNavigation';
import { SearchPickerInput, useActivePickerOption, useSearchPicker } from './SearchPickerControls';
import { textSearch } from './textSearch';
import './styles/intervention-picker.css';

type Option = { value: string; label: string; detail?: string };
type Picker = ReturnType<typeof useSearchPicker>;

function InterventionTrigger({
  picker,
  selection,
  value,
  placeholder,
  disabled,
  required,
}: {
  picker: Picker;
  selection?: Option;
  value: string;
  placeholder: string;
  disabled: boolean;
  required: boolean;
}) {
  const { id, open, trigger, show, close } = picker;
  return (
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
      onClick={() => (open ? close() : show())}
      onKeyDown={(event) => {
        const text = pickerInitialQuery(event);
        if (text === undefined) return;
        event.preventDefault();
        show(text);
      }}
    >
      <span id={id + '-value'}>
        <strong>{selection?.label || (value ? 'Selección no disponible' : placeholder)}</strong>
        {selection?.detail && <small>{selection.detail}</small>}
      </span>
      <ChevronDown size={17} aria-hidden="true" />
    </button>
  );
}

function InterventionChoice({
  id,
  option,
  selected,
  active,
  onMove,
  onChoose,
}: {
  id: string;
  option: Option;
  selected: boolean;
  active: boolean;
  onMove: () => void;
  onChoose: () => void;
}) {
  return (
    <button
      type="button"
      role="option"
      tabIndex={-1}
      id={id}
      className={active ? 'active' : ''}
      aria-selected={selected}
      onMouseMove={onMove}
      onClick={onChoose}
    >
      <span>
        <strong>{option.label}</strong>
        {option.detail && <small>{option.detail}</small>}
      </span>
      {selected && <Check size={16} aria-hidden="true" />}
    </button>
  );
}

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
  const picker = useSearchPicker(50);
  const { id, open, query, limit } = picker;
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
  const visible = filtered.slice(0, limit);
  const index = useActivePickerOption(id, open, picker.active, visible.length);
  const selection = options.find((option) => option.value === value);
  function choose(option: Option) {
    onChange(option.value);
    picker.close(true);
  }
  return (
    <div
      className="intervention-picker"
      ref={picker.root}
      onBlur={picker.onBlur}
      onKeyDown={picker.onEscape}
    >
      <span className="filter-label" id={id + '-label'}>
        <span>
          {label}
          {required && <span className="intervention-required" aria-hidden="true" />}
        </span>
      </span>
      <InterventionTrigger
        picker={picker}
        selection={selection}
        value={value}
        placeholder={placeholder}
        disabled={disabled}
        required={required}
      />
      {open && (
        <div className="intervention-picker-popover">
          <SearchPickerInput
            id={id}
            listId={id + '-list'}
            className="intervention-picker-search"
            label={'Buscar ' + label.toLocaleLowerCase('es')}
            placeholder="Escribe para buscar…"
            query={query}
            index={index}
            count={visible.length}
            onSearch={picker.search}
            onMove={picker.setActive}
            onSelect={(index) => choose(visible[index])}
            useBoundaries
          />
          <div role="listbox" id={id + '-list'} aria-label={label}>
            {visible.map((option, i) => (
              <InterventionChoice
                id={`${id}-${i}`}
                key={option.value}
                option={option}
                selected={value === option.value}
                active={i === index}
                onMove={() => picker.setActive(i)}
                onChoose={() => choose(option)}
              />
            ))}
          </div>
          {!visible.length && <p className="muted">Sin coincidencias.</p>}
          {filtered.length > limit && (
            <button type="button" className="text-button" onClick={picker.showMore}>
              Mostrar más ({filtered.length - limit})
            </button>
          )}
        </div>
      )}
    </div>
  );
}
