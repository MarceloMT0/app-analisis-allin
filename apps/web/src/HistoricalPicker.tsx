import { Check, ChevronDown, Cog, Square, SquareCheck } from 'lucide-react';
import { useMemo } from 'react';
import { SearchPickerInput, useActivePickerOption, useSearchPicker } from './SearchPickerControls';
import { textSearch } from './textSearch';

export type HistoricalIdentity = { component: string; system: string };
export const historicalIdentity = (item: HistoricalIdentity) =>
  JSON.stringify([item.component, item.system]);

type HistoricalPickerProps = {
  value: HistoricalIdentity;
  options: HistoricalIdentity[];
  disabled: boolean;
  emptyLabel?: string;
  searchLabel?: string;
} & (
  | {
      onChange: (item: HistoricalIdentity) => void;
      multiple?: undefined;
    }
  | {
      onChange?: never;
      multiple: {
        selected: HistoricalIdentity[];
        onChange: (items: HistoricalIdentity[]) => void;
      };
    }
);

function HistoricalChoice({
  item,
  id,
  selected,
  active,
  emptyLabel,
  multiple,
  onMove,
  onChoose,
}: {
  item: HistoricalIdentity;
  id: string;
  selected: boolean;
  active: boolean;
  emptyLabel: string;
  multiple: boolean;
  onMove: () => void;
  onChoose: () => void;
}) {
  return (
    <button
      type="button"
      role="option"
      tabIndex={-1}
      id={id}
      aria-selected={selected}
      className={active ? 'active' : ''}
      onMouseDown={(event) => {
        if (multiple) event.preventDefault();
      }}
      onMouseMove={onMove}
      onClick={onChoose}
    >
      <span>
        <strong>{item.component || emptyLabel}</strong>
        <small>{item.system}</small>
      </span>
      {multiple ? (
        selected ? (
          <SquareCheck size={17} aria-hidden="true" />
        ) : (
          <Square size={17} aria-hidden="true" />
        )
      ) : (
        selected && <Check size={17} aria-hidden="true" />
      )}
    </button>
  );
}

export function HistoricalPicker({
  value,
  options,
  onChange,
  disabled,
  emptyLabel = 'Seleccionar componente',
  searchLabel = 'Buscar componente histórico',
  multiple,
}: HistoricalPickerProps) {
  const picker = useSearchPicker(40);
  const { id, open, query, limit } = picker;
  const filtered = useMemo(() => {
    if (!open) return [];
    if (!query.trim()) return options;
    const matches = textSearch(query, { words: true, ignoreAccents: true });
    return options.filter((item) => matches(`${item.component} ${item.system}`));
  }, [open, options, query]);
  const visible = filtered.slice(0, limit);
  const selected = useActivePickerOption(id, open, picker.active, visible.length);
  const current = historicalIdentity(value);
  const selectedItems = new Set(multiple?.selected.map(historicalIdentity) ?? [current]);
  function choose(item: HistoricalIdentity) {
    if (multiple) {
      const identity = historicalIdentity(item);
      const kept = multiple.selected.filter((entry) => historicalIdentity(entry) !== identity);
      multiple.onChange(selectedItems.has(identity) ? kept : [...kept, item]);
      return;
    }
    onChange?.(item);
    picker.close(true);
  }
  return (
    <div
      className="history-picker"
      ref={picker.root}
      onBlur={picker.onBlur}
      onKeyDown={picker.onEscape}
    >
      <span id={`${id}-label`} className="filter-label history-icon-label">
        <Cog size={16} aria-hidden="true" />
        {multiple ? 'Componentes controlados' : 'Componente controlado'}
      </span>
      <button
        ref={picker.trigger}
        type="button"
        className="history-picker-trigger"
        disabled={disabled}
        aria-labelledby={`${id}-label`}
        aria-describedby={`${id}-value`}
        aria-expanded={open}
        aria-haspopup="listbox"
        aria-controls={`${id}-options`}
        onClick={() => (open ? picker.close() : picker.show())}
      >
        <span id={`${id}-value`}>
          {multiple && multiple.selected.length > 1
            ? `${multiple.selected.length} componentes seleccionados`
            : value.component || emptyLabel}
          {value.component && (!multiple || multiple.selected.length <= 1) && (
            <small>{value.system}</small>
          )}
        </span>
        <ChevronDown size={18} />
      </button>
      {open && (
        <div className="history-picker-popover">
          <SearchPickerInput
            id={id}
            listId={`${id}-options`}
            className="history-picker-search"
            label={searchLabel}
            placeholder="Nombre o sistema…"
            query={query}
            index={selected}
            count={visible.length}
            onSearch={picker.search}
            onMove={picker.setActive}
            onSelect={(index) => choose(visible[index])}
          />
          <div
            id={`${id}-options`}
            role="listbox"
            aria-label={searchLabel}
            aria-multiselectable={multiple ? true : undefined}
          >
            {visible.map((item, index) => {
              const identity = historicalIdentity(item);
              return (
                <HistoricalChoice
                  id={`${id}-${index}`}
                  key={identity}
                  item={item}
                  selected={selectedItems.has(identity)}
                  active={selected === index}
                  emptyLabel={emptyLabel}
                  multiple={Boolean(multiple)}
                  onMove={() => picker.setActive(index)}
                  onChoose={() => choose(item)}
                />
              );
            })}
            {!visible.length && (
              <p className="history-picker-empty">No hay componentes para esta búsqueda.</p>
            )}
          </div>
          {filtered.length > limit && (
            <button className="text-button" onClick={picker.showMore}>
              Mostrar más ({filtered.length - limit})
            </button>
          )}
        </div>
      )}
    </div>
  );
}
