import type { UseQueryResult } from '@tanstack/react-query';
import { ChevronRight } from 'lucide-react';
import {
  type StockOptions,
  type StockPage,
  type StockRow,
  type StockTab,
  stockNumber,
  stockStateLabels,
} from './stockData';
import { stockSiteLabel } from './stockWarehouses';
import { Empty, ErrorBox } from './ui';

const headings: Record<StockTab, string[]> = {
  coverage: ['Previsto', 'Stock observado', 'Saldo', 'Estado'],
  inventory: ['Condición', 'Stock observado', 'Sede', 'Demanda / movimientos'],
  review: ['Motivo'],
};

export function StockPager({
  total,
  at,
  size,
  busy,
  onChange,
}: {
  total: number;
  at: number;
  size: number;
  busy: boolean;
  onChange: (value: number) => void;
}) {
  return (
    <div className="stock-pager">
      <span>{total ? `${at + 1}–${Math.min(at + size, total)} de ${total}` : '0 resultados'}</span>
      <div>
        <button
          className="button secondary"
          disabled={busy || at === 0}
          onClick={() => onChange(Math.max(0, at - size))}
        >
          Anterior
        </button>
        <button
          className="button secondary"
          disabled={busy || at + size >= total}
          onClick={() => onChange(at + size)}
        >
          Siguiente
        </button>
      </div>
    </div>
  );
}

function ObservedStock({ row, showIssues = false }: { row: StockRow; showIssues?: boolean }) {
  return (
    <td>
      {stockNumber(row.stock)} {row.stock != null ? row.unit : ''}
      {showIssues && !!row.issues?.length && <small>Por revisar</small>}
    </td>
  );
}

function CoverageCells({ row }: { row: StockRow }) {
  const shortage = Number(row.shortage) > 0;
  return (
    <>
      <td>
        {stockNumber(row.prepare)} {row.unit}
        {row.partial && <small>Demanda parcial</small>}
      </td>
      <ObservedStock row={row} />
      <td className={shortage ? 'stock-shortage' : ''}>
        {row.shortage == null
          ? 'Por determinar'
          : shortage
            ? `${stockNumber(row.shortage)} ${row.unit} ${row.partial ? 'mínimo conocido' : 'de faltante'}`
            : `${stockNumber(row.remaining)} ${row.unit} de remanente`}
      </td>
      <td>
        <span className={`stock-state ${row.state}`}>
          {stockStateLabels[row.state || 'review']}
        </span>
      </td>
    </>
  );
}

function InventoryCells({
  row,
  mapping,
}: {
  row: StockRow;
  mapping: StockOptions['warehouse_sites'];
}) {
  return (
    <>
      <td>
        {row.condition}
        {row.active === false && <small>Inactivo o sin clasificación</small>}
      </td>
      <ObservedStock row={row} showIssues />
      <td>
        {row.warehouses?.map((code) => stockSiteLabel(code, mapping)).join(', ') || 'Sin sede'}
      </td>
      <td>
        {row.has_demand ? 'Con demanda prevista' : 'Sin demanda prevista'}
        <small>
          {row.recent_movement == null
            ? 'Sin información de movimientos'
            : row.recent_movement
              ? 'Con salidas recientes'
              : 'Sin salidas en 90 días'}
        </small>
      </td>
    </>
  );
}

function ReviewCell({
  row,
  metadata,
  location,
}: {
  row: StockRow;
  metadata: StockOptions;
  location: string;
}) {
  return (
    <td onClick={(event) => event.stopPropagation()}>
      {row.reason}
      {row.row_number && (
        <small>
          Fila {row.row_number} · {stockSiteLabel(row.warehouse || '', metadata.warehouse_sites)}
        </small>
      )}
      {row.padron && (
        <>
          <small>Padrón {row.padron}</small>
          <a
            className="link-button"
            href={`/app/flota/vehiculos/${encodeURIComponent(row.padron)}?${new URLSearchParams({ stockReturn: location, vehicleCalculation: metadata.preventive_calculation_id || '' })}`}
          >
            Abrir bus
          </a>
        </>
      )}
      {row.code && (
        <a
          className="link-button"
          href={`/app/catalogo/codigos/${encodeURIComponent(row.code)}?${new URLSearchParams({ stockReturn: location })}`}
        >
          Revisar código
        </a>
      )}
    </td>
  );
}

function ProductCell({ row, index, onOpen }: { row: StockRow; index: number; onOpen: () => void }) {
  const title = row.description || row.component || row.code;
  return (
    <td>
      <button
        id={`stock-row-${index}`}
        className="stock-product-button"
        disabled={!row.code}
        onClick={(event) => {
          event.stopPropagation();
          onOpen();
        }}
        aria-label={`Abrir ${title}`}
      >
        <strong>{title || 'Necesidad sin código'}</strong>
        <small>{row.code}</small>
        <small>{row.component}</small>
      </button>
    </td>
  );
}

function StockResultRow({
  row,
  index,
  tab,
  metadata,
  location,
  onOpen,
}: {
  row: StockRow;
  index: number;
  tab: StockTab;
  metadata: StockOptions;
  location: string;
  onOpen: (row: StockRow) => void;
}) {
  const open = () => {
    if (row.code) onOpen(row);
  };
  return (
    <tr className={row.code ? 'stock-clickable' : ''} onClick={open}>
      <ProductCell row={row} index={index} onOpen={open} />
      {tab === 'coverage' && <CoverageCells row={row} />}
      {tab === 'inventory' && <InventoryCells row={row} mapping={metadata.warehouse_sites} />}
      {tab === 'review' && <ReviewCell row={row} metadata={metadata} location={location} />}
      <td>
        <ChevronRight size={17} aria-hidden="true" />
      </td>
    </tr>
  );
}

export function StockResults({
  list,
  enabled,
  tab,
  metadata,
  location,
  offset,
  onOpen,
  onPage,
}: {
  list: UseQueryResult<StockPage>;
  enabled: boolean;
  tab: StockTab;
  metadata: StockOptions;
  location: string;
  offset: number;
  onOpen: (row: StockRow) => void;
  onPage: (offset: number) => void;
}) {
  if (list.isError) return <ErrorBox error={list.error} retry={() => void list.refetch()} />;
  if (!enabled || list.isPending) return <Empty title="Consultando resultados…" />;
  if (!list.data.items.length)
    return <Empty title="Sin coincidencias">Prueba otros filtros.</Empty>;
  return (
    <>
      <div className="table-scroll stock-table">
        <table>
          <thead>
            <tr>
              <th>Producto</th>
              {headings[tab].map((heading) => (
                <th key={heading}>{heading}</th>
              ))}
              <th>
                <span className="sr-only">Abrir detalle</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {list.data.items.map((row, index) => (
              <StockResultRow
                key={`${row.code}-${row.unit}-${index}`}
                row={row}
                index={index}
                tab={tab}
                metadata={metadata}
                location={location}
                onOpen={onOpen}
              />
            ))}
          </tbody>
        </table>
      </div>
      <StockPager
        total={list.data.total}
        at={offset}
        size={tab === 'review' ? 25 : 50}
        busy={list.isFetching}
        onChange={onPage}
      />
    </>
  );
}
