import type { ReactNode } from 'react';
import { ChevronRight } from 'lucide-react';
import { date, number } from './api';
import { navigate } from './navigation';
import type { DemandNeed, DemandProduct } from './scheduleDemandReader';

const money = new Intl.NumberFormat('es-PE', { style: 'currency', currency: 'PEN' });
const reasonLabels: Record<string, string> = {
  CODIGO_COMPATIBLE_NO_RESUELTO: 'No hay un código nuevo compatible en el historial.',
  COMPONENTE_AMBIGUO: 'El componente o sistema no está identificado de forma única.',
  CANTIDAD_NO_VALIDA: 'La cantidad del plan necesita revisión.',
  UNIDAD_NO_RESUELTA: 'La unidad no está identificada.',
  UNIDAD_NO_CONVERTIBLE: 'No se puede convertir la unidad con seguridad.',
  PRECIO_UNIDAD_NO_VERIFICABLE: 'La unidad del precio necesita confirmación.',
};

function DemandCost({ product }: { product: DemandProduct }) {
  const partial = product.missing_price_events > 0;
  return (
    <span>
      {partial && product.known_cost <= 0 ? 'Sin costo conocido' : money.format(product.known_cost)}
      {partial && <small>Costo parcial</small>}
    </span>
  );
}

export function DemandProductRow({
  product,
  expanded,
  toggle,
  children,
}: {
  product: DemandProduct;
  expanded: boolean;
  toggle: () => void;
  children: ReactNode;
}) {
  return (
    <article className={`schedule-demand-product${expanded ? ' is-open' : ''}`}>
      <button className="schedule-demand-product-row" aria-expanded={expanded} onClick={toggle}>
        <span className="schedule-demand-product-name">
          <strong>{product.description || product.component}</strong>
          <small>{product.code}</small>
        </span>
        <span>
          {number(product.quantity)} {product.unit}
        </span>
        <span>
          {number(product.buses)} buses · {number(product.events)} MP
        </span>
        <DemandCost product={product} />
        <ChevronRight size={18} aria-hidden="true" />
      </button>
      {children}
    </article>
  );
}

function projectedDate(need: DemandNeed) {
  return need.projected_date ? date(need.projected_date) : 'Sin estimación';
}

function NeedReference({ evidence }: { evidence: DemandNeed['selection_evidence'] }) {
  if (!evidence.date) return <p>No hay una salida compatible de referencia.</p>;
  return (
    <p>
      {date(evidence.date)} · OT {evidence.work_order || '—'} · Padrón {evidence.padron || '—'}
      {' · '}
      {evidence.description || 'Descripción no disponible'} · {evidence.code || 'Sin código'}
    </p>
  );
}

function DemandNeedEvidence({
  need,
  onOpen,
}: {
  need: DemandNeed;
  onOpen: (padron: string) => void;
}) {
  const evidence = need.selection_evidence;
  return (
    <details className="schedule-demand-evidence">
      <summary>Salida de referencia</summary>
      <NeedReference evidence={evidence} />
      {evidence.padron && evidence.padron !== need.padron && (
        <button className="text-button" onClick={() => onOpen(evidence.padron)}>
          Abrir padrón de origen
        </button>
      )}
    </details>
  );
}

export function DemandNeedRow({
  need,
  onOpen,
}: {
  need: DemandNeed;
  onOpen: (padron: string) => void;
}) {
  return (
    <article className="schedule-demand-need">
      <button className="schedule-demand-need-row" onClick={() => onOpen(need.padron)}>
        <span>
          <strong>Padrón {need.padron}</strong>
          <small>
            {need.family || 'Sin familia'} · {need.maintenance_type}
          </small>
        </span>
        <span>{projectedDate(need)}</span>
        <span>
          {number(need.quantity)} {need.unit}
        </span>
        <span>Historial {need.selection_origin === 'padron' ? 'del padrón' : 'de la flota'}</span>
      </button>
      <DemandNeedEvidence need={need} onOpen={onOpen} />
    </article>
  );
}

export function UnresolvedNeedRow({
  need,
  onOpen,
}: {
  need: DemandNeed;
  onOpen: (padron: string) => void;
}) {
  return (
    <article className="schedule-unresolved-row">
      <button className="schedule-unresolved-main" onClick={() => onOpen(need.padron)}>
        <span>
          <strong>
            Padrón {need.padron} · {need.maintenance_type}
          </strong>
          <small>
            {need.component || 'Componente sin identificar'} ·{' '}
            {need.original_code || 'Sin código de plan'}
          </small>
        </span>
        <span>{projectedDate(need)}</span>
        <span>{need.issues.map((issue) => reasonLabels[issue] || issue).join(' ')}</span>
      </button>
      {need.component && (
        <button
          className="text-button schedule-unresolved-catalog"
          onClick={() =>
            navigate(`/app/catalogo/componentes?query=${encodeURIComponent(need.component)}`)
          }
        >
          Abrir componente en Catálogo
        </button>
      )}
    </article>
  );
}
