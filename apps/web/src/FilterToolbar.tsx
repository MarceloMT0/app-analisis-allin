import {
  Children,
  cloneElement,
  isValidElement,
  useId,
  useRef,
  useState,
  type ReactElement,
  type ReactNode,
} from 'react';
import { SlidersHorizontal, X } from 'lucide-react';
import { MultiSelectFilter } from './MultiSelectFilter';

type FilterProps = Parameters<typeof MultiSelectFilter>[0];

function containsSearch(child: ReactNode): boolean {
  if (!isValidElement<{ children?: ReactNode; placeholder?: string; className?: string }>(child))
    return false;
  if (typeof child.type !== 'string') return false;
  return Boolean(
    child.props.className?.includes('search') ||
    (child.type === 'input' && child.props.placeholder) ||
    Children.toArray(child.props.children).some(containsSearch),
  );
}

// Compose the existing controlled filters so URL state and requests stay in each view.
export function FilterToolbar({
  children,
  className,
  additionalSelections = [],
}: {
  children: ReactNode;
  className: string;
  additionalSelections?: { key: string; label: string; value: string; remove: () => void }[];
}) {
  const [expanded, setExpanded] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const id = useId();
  const controls = Children.toArray(children);
  const selections = [
    ...additionalSelections,
    ...controls.flatMap((child) => {
      if (!isValidElement<FilterProps>(child) || child.type !== MultiSelectFilter) return [];
      const { label, selected, options, onChange } = child.props;
      return selected.map((value) => ({
        key: `${label}:${value}`,
        label,
        value: options.find((option) => option.value === value)?.label ?? value,
        remove: () => onChange(selected.filter((item) => item !== value)),
      }));
    }),
  ];

  return (
    <div
      className={`filter-toolbar${expanded ? ' filters-expanded' : ''}`}
      onKeyDown={(event) => {
        if (event.key === 'Escape' && expanded && !event.defaultPrevented) {
          event.stopPropagation();
          setExpanded(false);
          trigger.current?.focus();
        }
      }}
    >
      <button
        ref={trigger}
        type="button"
        className="filter-panel-toggle"
        aria-expanded={expanded}
        aria-controls={id}
        onClick={() => setExpanded((value) => !value)}
      >
        <SlidersHorizontal size={17} aria-hidden="true" />
        {expanded ? 'Cerrar filtros' : 'Filtros'}
        {selections.length > 0 && <span>{selections.length}</span>}
      </button>
      <div id={id} className={`${className} filter-controls`}>
        {controls.map((child) => {
          if (!isValidElement<{ className?: string; placeholder?: string }>(child)) return child;
          const isSearch = containsSearch(child);
          // View switches in Projection remain available alongside the search.
          const isViewSwitch =
            child.type === 'button' && !child.props.className?.includes('text-button');
          if (!isSearch && !isViewSwitch) return child;
          return cloneElement(child as ReactElement<Record<string, unknown>>, {
            'data-filter-keep': true,
          });
        })}
      </div>
      {selections.length > 0 && (
        <div className="active-filter-chips" aria-label="Filtros activos">
          {selections.map((selection) => (
            <button
              key={selection.key}
              type="button"
              className="filter-chip"
              aria-label={`Quitar ${selection.label}: ${selection.value}`}
              onClick={selection.remove}
            >
              <span>
                <span className="filter-chip-label">{selection.label}: </span>
                {selection.value}
              </span>
              <X size={14} aria-hidden="true" />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
