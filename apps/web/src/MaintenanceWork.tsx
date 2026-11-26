import { useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { Plus, RefreshCw, Wrench } from 'lucide-react';
import { InterventionAnnul, InterventionForm, type RecordRow } from './Interventions';
import { usePublicationState } from './publicationState';
import {
  useMaintenanceWorkAddress,
  useMaintenanceWorkDetail,
  useMaintenanceWorkHistory,
} from './MaintenanceWorkRead';
import { MaintenanceWorkDetail } from './MaintenanceWorkDetail';
import { MaintenanceWorkList } from './MaintenanceWorkList';
import { MaintenanceWorkFilters } from './MaintenanceWorkFilters';
import './styles/fleet-historical.css';
import './styles/maintenance-work.css';

function MaintenanceWorkHeading({
  register,
  refresh,
  waiting,
}: {
  register: () => void;
  refresh: () => void;
  waiting: boolean;
}) {
  return (
    <header className="page-heading">
      <div className="page-title-group">
        <span className="page-title-icon">
          <Wrench size={25} />
        </span>
        <div>
          <h1>Trabajos</h1>
          <p>Consulta y registra reparaciones y reemplazos de la flota.</p>
        </div>
      </div>
      <div className="work-actions">
        <button className="button secondary" disabled={waiting} onClick={refresh}>
          <RefreshCw size={17} /> Actualizar datos
        </button>
        <button className="button primary" onClick={register}>
          <Plus size={18} /> Registrar trabajo
        </button>
      </div>
    </header>
  );
}

export default function MaintenanceWork() {
  const { location, filters, update } = useMaintenanceWorkAddress();
  const { selected, offset, padron } = filters;
  const { detail, valid } = useMaintenanceWorkDetail(selected);
  const { history, waiting } = useMaintenanceWorkHistory(filters);
  const [register, setRegister] = useState(false);
  const [cancel, setCancel] = useState<RecordRow | null>(null);
  const client = useQueryClient();
  const publication = usePublicationState();
  return (
    <section className="maintenance-work" aria-label="Trabajos de mantenimiento">
      <MaintenanceWorkHeading
        register={() => setRegister(true)}
        waiting={waiting}
        refresh={() => void client.invalidateQueries({ queryKey: ['interventions'] })}
      />
      {publication.data?.active && (
        <p className="notice" role="status">
          Actualizando vencimientos…
        </p>
      )}
      <section className="work-panel">
        <MaintenanceWorkFilters
          filters={filters}
          components={history.data?.components}
          loaded={Boolean(history.data)}
          update={update}
        />
        <MaintenanceWorkList history={history} offset={offset} waiting={waiting} update={update} />
      </section>
      {selected && (
        <MaintenanceWorkDetail
          detail={detail}
          valid={valid}
          selected={selected}
          location={location}
          onClose={() => update({ work: '' })}
          onCancel={setCancel}
        />
      )}
      {register && (
        <InterventionForm
          workPresentation
          initial={{ padron }}
          onClose={() => setRegister(false)}
        />
      )}
      {cancel && <InterventionAnnul record={cancel} onClose={() => setCancel(null)} />}
    </section>
  );
}
