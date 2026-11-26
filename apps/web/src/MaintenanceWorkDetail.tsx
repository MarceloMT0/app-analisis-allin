import type { UseQueryResult } from '@tanstack/react-query';
import { ArrowUpRight } from 'lucide-react';
import { date, number } from './api';
import { kilometers } from './distanceFormat';
import { PartsLink } from './FleetPartsNavigation';
import type { RecordRow } from './Interventions';
import { workConditionLabel, workStatusLabel } from './MaintenanceWorkState';
import { Badge, Empty, ErrorBox, Modal } from './ui';

function MaintenanceWorkFacts({ row, location }: { row: RecordRow; location: string }) {
  return (
    <dl className="work-detail-grid">
      <div>
        <dt>Kilometraje al intervenir</dt>
        <dd>{kilometers(row.odometer_km)} km</dd>
      </div>
      <div>
        <dt>Vida asignada</dt>
        <dd>{kilometers(row.life_km)} km</dd>
      </div>
      <div>
        <dt>Cantidad</dt>
        <dd>{number(row.quantity ?? 1)}</dd>
      </div>
      {row.code && (
        <div>
          <dt>Código registrado</dt>
          <dd>{row.code}</dd>
        </div>
      )}
      {row.campaign_name && (
        <div>
          <dt>Campaña</dt>
          <dd>
            {row.campaign_id ? (
              <PartsLink
                className="text-button"
                href={`/app/mantenimiento/campanas?campaign=${encodeURIComponent(row.campaign_id)}&workReturn=${encodeURIComponent(location)}`}
              >
                {row.campaign_name} <ArrowUpRight size={14} />
              </PartsLink>
            ) : (
              row.campaign_name
            )}
          </dd>
        </div>
      )}
    </dl>
  );
}

function MaintenanceWorkDetailBody({
  row,
  location,
  onCancel,
}: {
  row: RecordRow;
  location: string;
  onCancel: (row: RecordRow) => void;
}) {
  return (
    <div className="work-detail-body">
      <div className="work-detail-summary">
        <Badge>{workStatusLabel(row.is_active)}</Badge>
        <span>{workConditionLabel(row.condition)}</span>
      </div>
      <div className="work-detail-date">
        <span>Fecha del trabajo</span>
        <strong>{date(row.performed_on)}</strong>
      </div>
      <MaintenanceWorkFacts row={row} location={location} />
      {row.notes && (
        <section className="work-notes">
          <h3>Observaciones</h3>
          <p>{row.notes}</p>
        </section>
      )}
      <footer className="work-detail-footer">
        <PartsLink
          className="text-button"
          href={`/app/flota/vehiculos/${encodeURIComponent(row.padron)}?workReturn=${encodeURIComponent(location)}`}
        >
          Abrir ficha del bus <ArrowUpRight size={16} />
        </PartsLink>
        {row.is_active && (
          <button className="text-button work-annul" onClick={() => onCancel(row)}>
            Anular trabajo
          </button>
        )}
      </footer>
    </div>
  );
}

type DetailProps = {
  detail: UseQueryResult<RecordRow, Error>;
  valid: boolean;
  selected: string;
  location: string;
  onClose: () => void;
  onCancel: (row: RecordRow) => void;
};

function MaintenanceWorkDetailContent({
  detail,
  valid,
  location,
  onCancel,
}: Omit<DetailProps, 'selected' | 'onClose'>) {
  if (!valid)
    return (
      <ErrorBox
        error={
          new Error(
            'El identificador del trabajo no es válido. Cierra el detalle y selecciona una fila.',
          )
        }
      />
    );
  if (detail.error) return <ErrorBox error={detail.error} retry={() => void detail.refetch()} />;
  if (!detail.data) return <Empty title="Cargando trabajo…" />;
  return <MaintenanceWorkDetailBody row={detail.data} location={location} onCancel={onCancel} />;
}

export function MaintenanceWorkDetail({
  detail,
  valid,
  selected,
  location,
  onClose,
  onCancel,
}: DetailProps) {
  const row = detail.data;
  return (
    <Modal
      open
      title={row?.component || 'Detalle del trabajo'}
      description={row ? `Padrón ${row.padron}${row.system ? ' · ' + row.system : ''}` : ''}
      onClose={onClose}
      closeOnOutside
      wide
      className="work-detail"
      returnFocusId={'work-' + selected}
    >
      <MaintenanceWorkDetailContent
        detail={detail}
        valid={valid}
        location={location}
        onCancel={onCancel}
      />
    </Modal>
  );
}
