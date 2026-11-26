import { Search } from 'lucide-react';
import { useEffect, useId, useRef, useState, type FocusEvent, type KeyboardEvent } from 'react';
import { pickerAction } from './pickerNavigation';
import { searchHint } from './textSearch';
import { useOutsidePointer } from './useOutsidePointer';

export function useSearchPicker(pageSize: number) {
  const id = useId();
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [active, setActive] = useState(0);
  const [limit, setLimit] = useState(pageSize);

  function search(text: string) {
    setQuery(text);
    setActive(0);
    setLimit(pageSize);
  }

  function show(text = '') {
    search(text);
    setOpen(true);
  }

  function close(focus = false) {
    setOpen(false);
    if (focus) trigger.current?.focus();
  }

  useOutsidePointer(open, root, setOpen);

  return {
    id,
    root,
    trigger,
    open,
    query,
    active,
    limit,
    search,
    show,
    close,
    setActive,
    showMore: () => setLimit((current) => current + pageSize),
    onBlur: (event: FocusEvent<HTMLDivElement>) => {
      if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) close();
    },
    onEscape: (event: KeyboardEvent<HTMLDivElement>) => {
      if (!open || event.key !== 'Escape') return;
      event.preventDefault();
      event.stopPropagation();
      close(true);
    },
  };
}

export function useActivePickerOption(id: string, open: boolean, active: number, count: number) {
  const index = Math.min(active, count - 1);
  useEffect(() => {
    if (open && index >= 0)
      document.getElementById(`${id}-${index}`)?.scrollIntoView({ block: 'nearest' });
  }, [id, open, index]);
  return index;
}

export function SearchPickerInput({
  id,
  listId,
  className,
  label,
  placeholder,
  query,
  index,
  count,
  onSearch,
  onMove,
  onSelect,
  useBoundaries = false,
}: {
  id: string;
  listId: string;
  className: string;
  label: string;
  placeholder: string;
  query: string;
  index: number;
  count: number;
  onSearch: (value: string) => void;
  onMove: (index: number) => void;
  onSelect: (index: number) => void;
  useBoundaries?: boolean;
}) {
  return (
    <div className={className}>
      <Search size={17} aria-hidden="true" />
      <input
        autoFocus
        role="combobox"
        aria-label={label}
        aria-autocomplete="list"
        aria-expanded="true"
        aria-controls={listId}
        aria-activedescendant={index >= 0 ? `${id}-${index}` : undefined}
        placeholder={placeholder}
        title={searchHint}
        value={query}
        onChange={(event) => onSearch(event.target.value)}
        onKeyDown={(event) => {
          const action = pickerAction(event.key, index, count, useBoundaries);
          if (action == null) return;
          event.preventDefault();
          if (action !== 'select') onMove(action.position);
          else if (index >= 0) onSelect(index);
        }}
      />
    </div>
  );
}
