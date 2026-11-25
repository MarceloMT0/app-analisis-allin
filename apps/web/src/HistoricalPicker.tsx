import { Check, ChevronDown, Cog } from 'lucide-react';
import { useMemo } from 'react';
import { SearchPickerInput, useActivePickerOption, useSearchPicker } from './SearchPickerControls';
import { textSearch } from './textSearch';

export type HistoricalIdentity = { component: string; system: string };
export const historicalIdentity = (item: HistoricalIdentity) =>
  JSON.stringify([item.component, item.system]);

function HistoricalChoice({
  item,
  id,
  selected,
  active,
  emptyLabel,
  onMove,
  onChoose,
}: {
  item: HistoricalIdentity;
  id: string;
  selected: boolean;
  active: boolean;
  emptyLabel: string;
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
      onMouseMove={onMove}
      onClick={onChoose}
    >
      <span>
        <strong>{item.component || emptyLabel}</strong>
        <small>{item.system}</small>
      </span>
      {selected && <Check size={17} />}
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
}: {
  value: HistoricalIdentity;
  options: HistoricalIdentity[];
  onChange: (item: HistoricalIdentity) => void;
  disabled: boolean;
  emptyLabel?: string;
  searchLabel?: string;
}) {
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
  function choose(item: HistoricalIdentity) {
    onChange(item);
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
        Componente controlado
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
          {value.component || emptyLabel}
          {value.component && <small>{value.system}</small>}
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
          <div id={`${id}-options`} role="listbox" aria-label={searchLabel}>
            {visible.map((item, index) => {
              const identity = historicalIdentity(item);
              return (
                <HistoricalChoice
                  id={`${id}-${index}`}
                  key={identity}
                  item={item}
                  selected={identity === current}
                  active={selected === index}
                  emptyLabel={emptyLabel}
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
