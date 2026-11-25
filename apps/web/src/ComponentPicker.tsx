import { useMemo, useState } from 'react';
import { Check, ChevronDown, LoaderCircle, Plus } from 'lucide-react';
import { componentPickerOptions } from './componentPickerOptions';
import { SearchPickerInput, useActivePickerOption, useSearchPicker } from './SearchPickerControls';
import './styles/component-picker.css';

type ComponentPickerProps = {
  value: string;
  options: string[];
  loading: boolean;
  error: Error | null;
  disabled?: boolean;
  onChange: (value: string) => void;
  onOpen?: () => void;
  retry: () => void;
};

function CatalogComponentCreate({
  initialName,
  onBack,
  onChoose,
}: {
  initialName: string;
  onBack: () => void;
  onChoose: (name: string) => void;
}) {
  const [name, setName] = useState(initialName);
  const trimmed = name.trim();
  return (
    <div className="component-picker-create">
      <label>
        Nombre del nuevo componente
        <input
          autoFocus
          value={name}
          onChange={(event) => setName(event.target.value.toUpperCase())}
          onKeyDown={(event) => {
            if (event.key === 'Enter' && trimmed) {
              event.preventDefault();
              onChoose(trimmed);
            }
          }}
        />
      </label>
      <p>Se asignará al guardar el código.</p>
      <div>
        <button type="button" className="text-button" onClick={onBack}>
          Volver a buscar
        </button>
        <button
          type="button"
          className="button primary"
          disabled={!trimmed}
          onClick={() => onChoose(trimmed)}
        >
          Usar nombre
        </button>
      </div>
    </div>
  );
}

function CatalogComponentStatus({
  loading,
  error,
  retry,
}: Pick<ComponentPickerProps, 'loading' | 'error' | 'retry'>) {
  return (
    <>
      {loading && (
        <div className="component-picker-message" role="status">
          <LoaderCircle size={16} /> Cargando componentes…
        </div>
      )}
      {error && (
        <div className="component-picker-message" role="alert">
          <span>No se pudo cargar el catálogo.</span>
          <button type="button" className="text-button" onClick={retry}>
            Reintentar
          </button>
        </div>
      )}
    </>
  );
}

function CatalogComponentChoice({
  id,
  option,
  selected,
  active,
  onMove,
  onChoose,
}: {
  id: string;
  option: string;
  selected: boolean;
  active: boolean;
  onMove: () => void;
  onChoose: () => void;
}) {
  return (
    <button
      type="button"
      role="option"
      aria-selected={selected}
      id={id}
      tabIndex={-1}
      className={active ? 'is-active' : ''}
      onPointerMove={onMove}
      onMouseDown={(event) => event.preventDefault()}
      onClick={onChoose}
    >
      <span>{option}</span>
      {selected && <Check size={16} />}
    </button>
  );
}

function CatalogComponentChoices({
  value,
  loading,
  error,
  retry,
  picker,
  visible,
  total,
  index,
  onChoose,
}: Pick<ComponentPickerProps, 'value' | 'loading' | 'error' | 'retry'> & {
  picker: ReturnType<typeof useSearchPicker>;
  visible: string[];
  total: number;
  index: number;
  onChoose: (name: string) => void;
}) {
  const { id, query } = picker;
  const [creating, setCreating] = useState(false);
  if (creating)
    return (
      <CatalogComponentCreate
        initialName={query.includes('*') ? '' : query.toUpperCase()}
        onBack={() => setCreating(false)}
        onChoose={onChoose}
      />
    );
  return (
    <>
      <SearchPickerInput
        id={id}
        listId={id + '-options'}
        className="component-picker-search"
        label="Buscar componente controlado"
        placeholder="Buscar por palabras o con *…"
        query={query}
        index={index}
        count={visible.length}
        onSearch={picker.search}
        onMove={picker.setActive}
        onSelect={(position) => onChoose(visible[position])}
      />
      <CatalogComponentStatus loading={loading} error={error} retry={retry} />
      <div
        className="component-picker-options"
        id={id + '-options'}
        role="listbox"
        aria-label="Componentes disponibles"
      >
        {visible.map((option, position) => (
          <CatalogComponentChoice
            id={id + '-' + position}
            key={option}
            option={option}
            selected={option === value}
            active={index === position}
            onMove={() => picker.setActive(position)}
            onChoose={() => onChoose(option)}
          />
        ))}
      </div>
      {!loading && !error && total === 0 && (
        <p className="component-picker-message">
          Sin coincidencias. Prueba otras palabras o usa *.
        </p>
      )}
      <footer>
        <span>
          {visible.length} de {total} componentes
        </span>
        {visible.length < total && (
          <button type="button" className="text-button" onClick={picker.showMore}>
            Mostrar más
          </button>
        )}
        <button type="button" className="text-button" onClick={() => setCreating(true)}>
          <Plus size={15} /> Nuevo componente
        </button>
      </footer>
    </>
  );
}

export function ComponentPicker({
  value,
  options,
  loading,
  error,
  disabled,
  onChange,
  onOpen,
  retry,
}: ComponentPickerProps) {
  const picker = useSearchPicker(40);
  const { id, open, query } = picker;
  const filtered = useMemo(
    () => componentPickerOptions(options, query, value),
    [options, query, value],
  );
  const visible = filtered.slice(0, picker.limit);
  const index = useActivePickerOption(id, open, picker.active, visible.length);
  function choose(name: string) {
    onChange(name);
    picker.close(true);
  }
  return (
    <div
      className="component-picker"
      ref={picker.root}
      onBlur={picker.onBlur}
      onKeyDown={picker.onEscape}
    >
      <span id={id + '-label'}>Componente controlado</span>
      <button
        type="button"
        ref={picker.trigger}
        className="component-picker-trigger"
        disabled={disabled}
        aria-labelledby={id + '-label'}
        aria-describedby={id + '-value'}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={id + '-options'}
        onClick={() => {
          if (open) {
            picker.close();
            return;
          }
          picker.show();
          onOpen?.();
        }}
      >
        <span id={id + '-value'}>{value || 'Seleccionar componente'}</span>
        <ChevronDown size={17} />
      </button>
      {open && (
        <div className="component-picker-popover">
          <CatalogComponentChoices
            value={value}
            loading={loading}
            error={error}
            retry={retry}
            picker={picker}
            visible={visible}
            total={filtered.length}
            index={index}
            onChoose={choose}
          />
        </div>
      )}
    </div>
  );
}
