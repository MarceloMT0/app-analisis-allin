import { useQuery } from '@tanstack/react-query';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { appApi, date } from './api';
import { formatLiquidChartNumber } from './liquidChartGeometry';
import type { LiquidOutputs } from './liquidConsumptionApi';
import { liquidEvidencePageSize, liquidEvidenceRequest } from './liquidEvidence';
import { fleetPageCaption, fleetPageState } from './listControls';
import { sameReadScope } from './queryFilters';
import { SiteLabels } from './SiteFilter';
import { Empty, ErrorBox } from './ui';

export const liquidQuantity = (value: number | null) =>
  value == null ? '—' : formatLiquidChartNumber(value);

function LiquidEvidencePager({
  offset,
  total,
  page,
  disabled,
}: {
  offset: number;
  total: number;
  page: (offset: number) => void;
  disabled: boolean;
}) {
  const state = fleetPageState(total, offset, liquidEvidencePageSize, disabled);
  return (
    <div className="liquid-pager">
      <small>{fleetPageCaption(state.range, String(total))}</small>
      <button
        type="button"
        aria-label="Página anterior"
        disabled={state.previousDisabled}
        onClick={() => page(state.previous)}
      >
        <ChevronLeft size={18} />
      </button>
      <button
        type="button"
        aria-label="Página siguiente"
        disabled={state.nextDisabled}
        onClick={() => page(state.next)}
      >
        <ChevronRight size={18} />
      </button>
    </div>
  );
}

type OutputRow = LiquidOutputs['items'][number];

function LiquidOutputQuantity({ row }: { row: OutputRow }) {
  const original =
    row.original_quantity == null
      ? undefined
      : `Original ERP: ${liquidQuantity(row.original_quantity)} ${row.original_unit || 'Sin unidad'}`;
  return (
    <td title={original}>
      {liquidQuantity(row.quantity)} {row.unit || 'Sin unidad'}
      {row.assumed_unit && <small>Unidad asumida · {row.assumed_unit}</small>}
    </td>
  );
}

function LiquidOutputRow({ row }: { row: OutputRow }) {
  return (
    <tr>
      <td>
        {date(row.day)}
        <small>{row.work_order || 'Sin OT'}</small>
        <SiteLabels sites={row.site ? [row.site] : undefined} />
      </td>
      <td>
        <strong>{row.description || 'Sin descripción registrada'}</strong>
        <small>Código ERP · {row.code}</small>
        {row.issue && <small className="liquid-excess">{row.issue}</small>}
      </td>
      <LiquidOutputQuantity row={row} />
    </tr>
  );
}

function LiquidEvidenceTable({ data }: { data: LiquidOutputs }) {
  return (
    <>
      <div className="liquid-table-scroll">
        <table className="liquid-table" aria-label="Salidas del líquido">
          <thead>
            <tr>
              <th>Fecha / OT</th>
              <th>Producto registrado</th>
              <th>Cantidad</th>
            </tr>
          </thead>
          <tbody>
            {data.items.map((row) => (
              <LiquidOutputRow key={row.source_row} row={row} />
            ))}
          </tbody>
        </table>
      </div>
      {!data.total && <Empty title="Sin salidas en este periodo" />}
    </>
  );
}

export function LiquidOutputRows({
  padron,
  calculation,
  liquid,
  unit = 'GLN',
  from,
  to,
  offset,
  onPage,
}: {
  padron: string;
  calculation: string;
  liquid: string;
  unit?: string;
  from: string;
  to: string;
  offset: number;
  onPage: (offset: number) => void;
}) {
  const request = liquidEvidenceRequest(calculation, liquid, unit, from, to, offset);
  const evidence = useQuery({
    staleTime: Infinity,
    queryKey: ['liquid-evidence', padron, request],
    queryFn: ({ signal }) =>
      appApi<LiquidOutputs>(
        `/ficha/consumo-liquidos/padrones/${encodeURIComponent(padron)}/salidas?${request}`,
        { signal },
      ),
    placeholderData: (previous, previousQuery) =>
      sameReadScope(previousQuery?.queryKey.at(-1), request) ? previous : undefined,
  });
  return (
    <>
      {evidence.error && <ErrorBox error={evidence.error} retry={() => void evidence.refetch()} />}
      {evidence.isPending && <p role="status">Cargando salidas…</p>}
      {evidence.data && (
        <>
          <LiquidEvidenceTable data={evidence.data} />
          <LiquidEvidencePager
            offset={offset}
            total={evidence.data.total}
            page={onPage}
            disabled={evidence.isPlaceholderData}
          />
        </>
      )}
    </>
  );
}
