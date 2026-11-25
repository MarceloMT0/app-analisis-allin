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
import { filterLabel } from './listControls';
import { MultiSelectFilter } from './MultiSelectFilter';

type FilterProps = Parameters<typeof MultiSelectFilter>[0];
type FilterChip = { key: string; label: string; value: string; remove: () => void };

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

function chipsFromControl(child: ReactNode): FilterChip[] {
  if (!isValidElement<FilterProps>(child) || child.type !== MultiSelectFilter) return [];
  const { label, selected, options, onChange } = child.props;
  return selected.map((value) => ({
    key: `${label}:${value}`,
    label,
    value: filterLabel(options, value) ?? value,
    remove: () => onChange(selected.filter((item) => item !== value)),
  }));
}

function keepVisibleControl(child: ReactNode) {
  if (!isValidElement<{ className?: string; placeholder?: string }>(child)) return child;
  const isSearch = containsSearch(child);
  // View switches in Projection remain available alongside the search.
  const isViewSwitch = child.type === 'button' && !child.props.className?.includes('text-button');
  if (!isSearch && !isViewSwitch) return child;
  return cloneElement(child as ReactElement<Record<string, unknown>>, {
    'data-filter-keep': true,
  });
}

function ActiveFilterChips({ selections }: { selections: FilterChip[] }) {
  if (!selections.length) return null;
  return (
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
  additionalSelections?: FilterChip[];
}) {
  const [expanded, setExpanded] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const id = useId();
  const controls = Children.toArray(children);
  const selections = [...additionalSelections, ...controls.flatMap(chipsFromControl)];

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
        {controls.map(keepVisibleControl)}
      </div>
      <ActiveFilterChips selections={selections} />
    </div>
  );
}
