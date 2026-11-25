import { useEffect, useId, useRef, useState, type KeyboardEvent } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Info } from 'lucide-react';
import { appApi, date } from './api';
import { stockWarehouseLabel } from './stockWarehouses';
import { publicationCoverageCalculation } from './publicationCoverage';
import './styles/data-freshness.css';

type Coverage = {
  calculation_id: string | null;
  batch_key: string;
  salidas_through: string | null;
  kilometraje_through: string | null;
  stock_captured_at?: string | null;
  demand_cutoff?: string | null;
  stock_scope?: { kind: string; warehouse?: string } | null;
};

function usePopover(location: string) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  useEffect(() => setOpen(false), [location]);
  useEffect(() => {
    if (!open) return;
    const outside = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener('pointerdown', outside);
    return () => document.removeEventListener('pointerdown', outside);
  }, [open]);
  return { root, open, setOpen };
}

function useCoverage(calculation: string | null, open: boolean) {
  return useQuery({
    queryKey: ['publication-coverage', calculation || 'latest'],
    enabled: open,
    staleTime: Infinity,
    retry: false,
    queryFn: ({ signal }) =>
      appApi<Coverage>(
        '/preventivos/publicaciones/cobertura' +
          (calculation ? '?' + new URLSearchParams({ calculation_id: calculation }) : ''),
        { signal },
      ),
  });
}

function closeOnEscape(event: KeyboardEvent, close: () => void) {
  if (event.key !== 'Escape') return;
  event.preventDefault();
  event.stopPropagation();
  close();
}

function stockScope(scope: Coverage['stock_scope']) {
  if (scope?.kind === 'all') return 'Todos los depósitos';
  if (scope?.kind === 'warehouse') return stockWarehouseLabel(scope.warehouse || '');
  return 'Parcial';
}

function StockDates({ coverage }: { coverage: Coverage }) {
  if (!coverage.stock_captured_at) return null;
  return (
    <>
      <div>
        <dt>Stock capturado</dt>
        <dd>
          {new Date(coverage.stock_captured_at).toLocaleString('es-PE', {
            timeZone: 'America/Lima',
          })}
        </dd>
      </div>
      <div>
        <dt>Demanda al</dt>
        <dd>{date(coverage.demand_cutoff)}</dd>
      </div>
      <div>
        <dt>Alcance del stock</dt>
        <dd>{stockScope(coverage.stock_scope)}</dd>
      </div>
    </>
  );
}

function PublishedDates({ coverage }: { coverage: ReturnType<typeof useCoverage> }) {
  if (coverage.isPending) return <p>Consultando fechas…</p>;
  if (coverage.isError) return <p>Fechas no disponibles.</p>;
  const data = coverage.data;
  if (!data.calculation_id) return <p>Sin publicación disponible.</p>;
  return (
    <dl>
      <StockDates coverage={data} />
      <div>
        <dt>Salidas hasta</dt>
        <dd>{data.salidas_through ? date(data.salidas_through) : 'Sin fecha disponible'}</dd>
      </div>
      <div>
        <dt>Kilometraje hasta</dt>
        <dd>
          {data.kilometraje_through ? date(data.kilometraje_through) : 'Sin fecha disponible'}
        </dd>
      </div>
    </dl>
  );
}

export function DataFreshness({
  location,
  latestCalculation,
}: {
  location: string;
  latestCalculation: string | null;
}) {
  const calculation = publicationCoverageCalculation(
    new URL(location, window.location.origin),
    latestCalculation,
  );
  const { root, open, setOpen } = usePopover(location);
  const id = useId();
  const coverage = useCoverage(calculation, open);
  return (
    <div
      className="data-freshness"
      ref={root}
      onPointerEnter={(event) => {
        if (event.pointerType !== 'touch') setOpen(true);
      }}
      onPointerLeave={() => {
        if (!root.current?.contains(document.activeElement)) setOpen(false);
      }}
      onFocus={() => setOpen(true)}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false);
      }}
      onKeyDown={(event) => closeOnEscape(event, () => setOpen(false))}
    >
      <button
        className="data-freshness-trigger"
        type="button"
        aria-label="Actualización de Salidas y Kilometraje"
        aria-describedby={open ? id : undefined}
        onClick={() => setOpen(true)}
      >
        <Info size={19} aria-hidden="true" />
      </button>
      {open && (
        <div className="data-freshness-tip" role="tooltip" id={id}>
          <strong>Últimos registros publicados</strong>
          <PublishedDates coverage={coverage} />
        </div>
      )}
    </div>
  );
}
