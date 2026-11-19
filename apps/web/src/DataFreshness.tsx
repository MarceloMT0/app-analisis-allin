import { useEffect, useId, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Info } from 'lucide-react';
import { appApi, date } from './api';
import { stockWarehouseLabel } from './stockWarehouses';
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

export function DataFreshness({
  location,
  latestCalculation,
}: {
  location: string;
  latestCalculation: string | null;
}) {
  const params = new URL(location, window.location.origin).searchParams;
  const pinned = [
    'stockCalculation',
    'analysisCalculation',
    'partsCalculation',
    'vehicleCalculation',
    'criticalCalculation',
    'historyCalculation',
    'liquidCalculation',
    'scheduleCalculation',
    'alertsCalculation',
    'mileageCalculation',
    ...(new URL(location, window.location.origin).pathname === '/app/datos/salidas/repeticiones'
      ? ['repeatedCalculation']
      : []),
    ...(new URL(location, window.location.origin).pathname === '/app/datos/salidas' &&
    !['resumen', 'componente'].includes(params.get('view') || '')
      ? ['outputsCalculation']
      : []),
  ]
    .map((key) => params.get(key))
    .find(Boolean);
  const calculation = pinned || latestCalculation;
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const id = useId();
  useEffect(() => setOpen(false), [location]);
  useEffect(() => {
    if (!open) return;
    const outside = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener('pointerdown', outside);
    return () => document.removeEventListener('pointerdown', outside);
  }, [open]);
  const coverage = useQuery({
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
      onKeyDown={(event) => {
        if (event.key === 'Escape') {
          event.preventDefault();
          event.stopPropagation();
          setOpen(false);
        }
      }}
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
          {coverage.isPending ? (
            <p>Consultando fechas…</p>
          ) : coverage.isError ? (
            <p>Fechas no disponibles.</p>
          ) : !coverage.data.calculation_id ? (
            <p>Sin publicación disponible.</p>
          ) : (
            <dl>
              {coverage.data.stock_captured_at && (
                <>
                  <div>
                    <dt>Stock capturado</dt>
                    <dd>
                      {new Date(coverage.data.stock_captured_at).toLocaleString('es-PE', {
                        timeZone: 'America/Lima',
                      })}
                    </dd>
                  </div>
                  <div>
                    <dt>Demanda al</dt>
                    <dd>{date(coverage.data.demand_cutoff!)}</dd>
                  </div>
                  <div>
                    <dt>Alcance del stock</dt>
                    <dd>
                      {coverage.data.stock_scope?.kind === 'all'
                        ? 'Todos los depósitos'
                        : coverage.data.stock_scope?.kind === 'warehouse'
                          ? stockWarehouseLabel(coverage.data.stock_scope.warehouse || '')
                          : 'Parcial'}
                    </dd>
                  </div>
                </>
              )}
              <div>
                <dt>Salidas hasta</dt>
                <dd>
                  {coverage.data.salidas_through
                    ? date(coverage.data.salidas_through)
                    : 'Sin fecha disponible'}
                </dd>
              </div>
              <div>
                <dt>Kilometraje hasta</dt>
                <dd>
                  {coverage.data.kilometraje_through
                    ? date(coverage.data.kilometraje_through)
                    : 'Sin fecha disponible'}
                </dd>
              </div>
            </dl>
          )}
        </div>
      )}
    </div>
  );
}
