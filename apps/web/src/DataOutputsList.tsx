import type { UseQueryResult } from '@tanstack/react-query';
import { ChevronRight } from 'lucide-react';
import { date, number, type AnalysisOutput, type AnalysisOutputs } from './api';
import { outputPageSize } from './dataOutputsRead';
import { fleetPageCaption, fleetPageState } from './listControls';
import { SiteLabels } from './SiteFilter';
import { Empty, ErrorBox } from './ui';

export const outputQuantity = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 6 });

export function OutputProductName({ description }: { description: string }) {
  const [main, ...rest] = description.split('|');
  return (
    <>
      <strong>{main.trim() || 'Descripción no disponible'}</strong>
      {rest.length > 0 && <small>{rest.join(' | ').trim()}</small>}
    </>
  );
}

function MovementRow({
  row,
  busy,
  selected,
  open,
}: {
  row: AnalysisOutput;
  busy: boolean;
  selected: boolean;
  open: () => void;
}) {
  return (
    <tr onClick={open} className={selected ? 'selected' : ''}>
      <td>
        {date(row.movement_date)}
        <small>{row.work_order ? 'OT ' + row.work_order : 'Sin OT'}</small>
      </td>
      <td>
        <button
          id={'data-output-' + row.id}
          className="data-output-row-trigger"
          aria-label={`Abrir salida de ${row.description || row.code} del padrón ${row.padron}`}
          disabled={busy}
          onClick={(event) => {
            event.stopPropagation();
            open();
          }}
        >
          <OutputProductName description={row.description} />
          {!row.component && <small className="muted">Sin clasificar</small>}
          <SiteLabels sites={row.sites} />
        </button>
      </td>
      <td>{row.padron ? 'Padrón ' + row.padron : 'Sin padrón'}</td>
      <td className="data-output-quantity">
        {outputQuantity.format(row.quantity)} {row.unit || 'Sin unidad'}
      </td>
      <td>
        <ChevronRight size={18} />
      </td>
    </tr>
  );
}

function MovementsTable({
  data,
  busy,
  selected,
  open,
}: {
  data: AnalysisOutputs;
  busy: boolean;
  selected: string;
  open: (id: number) => void;
}) {
  if (!data.items.length)
    return (
      <Empty
        title={data.total ? 'Esta página no tiene movimientos' : 'Sin salidas para esta consulta'}
      />
    );
  return (
    <div className="table-scroll">
      <table className="data-output-table">
        <thead>
          <tr>
            <th>Fecha / OT</th>
            <th>Producto</th>
            <th>Bus</th>
            <th>Cantidad</th>
            <th aria-label="Detalle" />
          </tr>
        </thead>
        <tbody>
          {data.items.map((row) => (
            <MovementRow
              key={row.id}
              row={row}
              busy={busy}
              selected={selected === String(row.id)}
              open={() => {
                if (!busy) open(row.id);
              }}
            />
          ))}
        </tbody>
      </table>
    </div>
  );
}

function MovementPages({
  data,
  offset,
  busy,
  onPage,
}: {
  data: AnalysisOutputs;
  offset: number;
  busy: boolean;
  onPage: (offset: number | null) => void;
}) {
  const controls = fleetPageState(data.total, offset, outputPageSize, busy);
  const range = data.items.length ? controls.range : null;
  return (
    <nav className="data-output-pages" aria-label="Páginas de salidas">
      <span>{fleetPageCaption(range, number(data.total))}</span>
      <div>
        {offset >= data.total && offset > 0 && (
          <button className="text-button" onClick={() => onPage(null)}>
            Primera página
          </button>
        )}
        <button
          className="button secondary"
          disabled={controls.previousDisabled}
          onClick={() => onPage(controls.previous)}
        >
          Anterior
        </button>
        <button
          className="button secondary"
          disabled={controls.nextDisabled}
          onClick={() => onPage(controls.next)}
        >
          Siguiente
        </button>
      </div>
    </nav>
  );
}

export function DataOutputsList({
  list,
  filterError,
  offset,
  busy,
  selected,
  open,
  onPage,
}: {
  list: UseQueryResult<AnalysisOutputs>;
  filterError: string | null;
  offset: number;
  busy: boolean;
  selected: string;
  open: (id: number) => void;
  onPage: (offset: number | null) => void;
}) {
  const { data, error, refetch } = list;
  if (filterError) return <ErrorBox error={new Error(filterError)} />;
  if (error) return <ErrorBox error={error} retry={() => void refetch()} />;
  if (!data) return <Empty title="Consultando salidas…" />;
  return (
    <section className="data-output-panel" aria-label="Movimientos ERP">
      <p className="data-output-count" role="status">
        {number(data.total)} {data.total === 1 ? 'movimiento' : 'movimientos'}
        {busy ? ' · Actualizando…' : ''}
        <small>Salidas netas</small>
      </p>
      <MovementsTable data={data} busy={busy} selected={selected} open={open} />
      <MovementPages data={data} offset={offset} busy={busy} onPage={onPage} />
    </section>
  );
}
