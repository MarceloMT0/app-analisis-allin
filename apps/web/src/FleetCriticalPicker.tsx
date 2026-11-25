import type { UseQueryResult } from '@tanstack/react-query';
import { ChevronDown, Search, X } from 'lucide-react';
import { useEffect, useRef, type KeyboardEvent, type Ref } from 'react';
import type { FichaComponentPanel } from './api';
import {
  criticalPageSize,
  criticalSelectionId,
  criticalSelectionLimit,
  type CriticalSelection,
  updateCriticalQuery,
} from './fleetCriticalQuery';
import { FleetPager } from './FleetPager';
import { MultiSelectFilter } from './MultiSelectFilter';
import { searchHint } from './textSearch';
import { Empty, ErrorBox } from './ui';

function PickerTrigger({
  open,
  planned,
  count,
  trigger,
  onOpen,
}: {
  open: boolean;
  planned: boolean;
  count: number;
  trigger: Ref<HTMLButtonElement>;
  onOpen: (value: boolean) => void;
}) {
  return (
    <button
      className="critical-picker-trigger"
      type="button"
      ref={trigger}
      aria-label="Elegir componentes"
      aria-haspopup="dialog"
      aria-expanded={open}
      aria-controls={open ? 'critical-picker-popover' : undefined}
      disabled={planned}
      onClick={() => onOpen(!open)}
      onKeyDown={(event) => {
        if (event.key === 'ArrowDown') {
          event.preventDefault();
          onOpen(true);
        }
      }}
    >
      <span>
        {planned
          ? 'Componentes de planes preventivos'
          : count
            ? `${count} ${count === 1 ? 'seleccionado' : 'seleccionados'}`
            : 'Seleccionar componentes…'}
      </span>
      <ChevronDown size={17} />
    </button>
  );
}

function PickerItems({
  catalog,
  busy,
  selected,
  onToggle,
}: {
  catalog: UseQueryResult<FichaComponentPanel>;
  busy: boolean;
  selected: CriticalSelection[];
  onToggle: (value: CriticalSelection) => void;
}) {
  if (catalog.error) return <ErrorBox error={catalog.error} retry={() => void catalog.refetch()} />;
  if (catalog.isPending) return <Empty title="Cargando componentes…" />;
  if (!catalog.data?.items.length) return <Empty title="No hay componentes con esta búsqueda" />;
  const selectedIds = new Set(selected.map(criticalSelectionId));
  return (
    <div
      className="critical-options"
      role="group"
      aria-label="Elegir componentes críticos"
      aria-busy={busy}
    >
      {catalog.data.items.map((item) => {
        const id = criticalSelectionId(item);
        const checked = selectedIds.has(id);
        const system = item.system || 'Sin sistema';
        return (
          <label key={id}>
            <input
              type="checkbox"
              aria-label={`${item.component} · ${system}`}
              checked={checked}
              disabled={busy || (!checked && selected.length >= criticalSelectionLimit)}
              onChange={() => onToggle(item)}
            />
            <span>
              <strong>{item.component}</strong>
              <small>{system}</small>
            </span>
          </label>
        );
      })}
    </div>
  );
}

function usePickerFocus(open: boolean, onOpen: (value: boolean) => void) {
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (!open) return;
    input.current?.focus();
    const outside = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) onOpen(false);
    };
    document.addEventListener('pointerdown', outside);
    return () => document.removeEventListener('pointerdown', outside);
  }, [open, onOpen]);
  function closeAndFocus() {
    onOpen(false);
    trigger.current?.focus();
  }
  return { root, trigger, input, closeAndFocus };
}

function closeOnEscape(event: KeyboardEvent, open: boolean, close: () => void) {
  if (event.key !== 'Escape' || !open || event.defaultPrevented) return;
  event.preventDefault();
  event.stopPropagation();
  close();
}

function PickerFilters({
  input,
  search,
  systems,
  choices,
  onSearch,
}: {
  input: Ref<HTMLInputElement>;
  search: string;
  systems: string[];
  choices?: string[];
  onSearch: (value: string) => void;
}) {
  return (
    <div className="critical-picker-filters">
      <div className="input-icon">
        <Search size={16} />
        <input
          ref={input}
          aria-label="Buscar componente crítico"
          title={searchHint}
          placeholder="Buscar componente…"
          maxLength={100}
          value={search}
          onChange={(event) => onSearch(event.target.value)}
        />
      </div>
      <MultiSelectFilter
        label="Sistema"
        ariaLabel="Sistema de componentes críticos"
        emptyLabel="Todos"
        options={(choices ?? []).map((value) => ({ value, label: value }))}
        selected={systems}
        onChange={(system) => updateCriticalQuery({ system, criticalPickerOffset: null }, false)}
      />
      <button
        className="text-button"
        onClick={() => {
          onSearch('');
          updateCriticalQuery({ query: null, system: null, criticalPickerOffset: null }, false);
        }}
      >
        Limpiar búsqueda
      </button>
    </div>
  );
}

function PickerPageControls({
  catalog,
  offset,
  busy,
  count,
  onPage,
  close,
}: {
  catalog: UseQueryResult<FichaComponentPanel>;
  offset: number;
  busy: boolean;
  count: number;
  onPage: (value: number) => void;
  close: () => void;
}) {
  return (
    <>
      <FleetPager
        limit={criticalPageSize}
        label="Paginación de componentes críticos"
        offset={offset}
        total={catalog.data?.total || 0}
        busy={busy}
        onChange={onPage}
      />
      <div className="critical-picker-footer">
        <span role="status">
          {count === criticalSelectionLimit
            ? 'Máximo de 20 componentes.'
            : `${count} de ${criticalSelectionLimit} seleccionados`}
        </span>
        <button className="button primary" onClick={close}>
          Listo
        </button>
      </div>
    </>
  );
}

export function FleetCriticalPicker({
  open,
  planned,
  catalog,
  busy,
  selected,
  systems,
  search,
  offset,
  onSearch,
  onOpen,
  onToggle,
}: {
  open: boolean;
  planned: boolean;
  catalog: UseQueryResult<FichaComponentPanel>;
  busy: boolean;
  selected: CriticalSelection[];
  systems: string[];
  search: string;
  offset: number;
  onSearch: (value: string) => void;
  onOpen: (value: boolean) => void;
  onToggle: (value: CriticalSelection) => void;
}) {
  const { root, trigger, input, closeAndFocus } = usePickerFocus(open, onOpen);
  const items = useRef<HTMLDivElement>(null);
  function page(value: number) {
    updateCriticalQuery({ criticalPickerOffset: String(value) }, false, true);
    requestAnimationFrame(() => items.current?.focus({ preventScroll: true }));
  }
  return (
    <div
      className="critical-picker"
      ref={root}
      onBlur={(event) => {
        if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget))
          onOpen(false);
      }}
      onKeyDown={(event) => closeOnEscape(event, open, closeAndFocus)}
    >
      <span className="filter-label" id="critical-picker-label">
        Componentes
      </span>
      <PickerTrigger
        open={open}
        planned={planned}
        count={selected.length}
        trigger={trigger}
        onOpen={onOpen}
      />
      {open && !planned && (
        <div
          id="critical-picker-popover"
          role="dialog"
          aria-label="Seleccionar componentes críticos"
          className="critical-picker-popover"
        >
          <div className="critical-picker-header">
            <strong>Elegir componentes</strong>
            <button
              type="button"
              className="icon-button"
              aria-label="Cerrar selector de componentes"
              onClick={closeAndFocus}
            >
              <X size={16} />
            </button>
          </div>
          <div className="critical-picker-body">
            <PickerFilters
              input={input}
              search={search}
              systems={systems}
              choices={catalog.data?.systems}
              onSearch={onSearch}
            />
            <div ref={items} tabIndex={-1}>
              <PickerItems catalog={catalog} busy={busy} selected={selected} onToggle={onToggle} />
            </div>
            <PickerPageControls
              catalog={catalog}
              offset={offset}
              busy={busy}
              count={selected.length}
              onPage={page}
              close={closeAndFocus}
            />
          </div>
        </div>
      )}
    </div>
  );
}
