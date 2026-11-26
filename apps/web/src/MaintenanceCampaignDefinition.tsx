import { number } from './api';
import { kilometers } from './distanceFormat';
import type { Campaign } from './Interventions';
import { workConditionLabel } from './MaintenanceWorkState';

type Codes = Record<string, string>;
function CampaignDefinitionRow({
  item,
  codeDescriptions,
}: {
  item: Campaign['items'][number];
  codeDescriptions: Codes;
}) {
  return (
    <tr>
      <td>
        <strong>{item.component}</strong>
        <small>{item.system || 'Sin sistema'}</small>
        {item.code && (
          <small>
            {codeDescriptions[item.code] || 'Descripción no disponible'}
            <br />
            {item.code}
          </small>
        )}
        {item.notes && <small>{item.notes}</small>}
      </td>
      <td>{workConditionLabel(item.condition)}</td>
      <td>{number(item.quantity ?? 1)}</td>
      <td>{item.life_km == null ? 'Automática por padrón' : kilometers(item.life_km) + ' km'}</td>
    </tr>
  );
}

export function MaintenanceCampaignDefinition({
  campaign,
  codeDescriptions,
}: {
  campaign: Campaign;
  codeDescriptions: Codes;
}) {
  return (
    <>
      {campaign.notes && <p className="campaign-notes">{campaign.notes}</p>}
      <div className="table-scroll">
        <table className="campaign-table">
          <thead>
            <tr>
              <th>Componente controlado</th>
              <th>Trabajo</th>
              <th>Cantidad por bus</th>
              <th>Vida asignada</th>
            </tr>
          </thead>
          <tbody>
            {campaign.items.map((item) => (
              <CampaignDefinitionRow
                key={JSON.stringify([item.component, item.system])}
                item={item}
                codeDescriptions={codeDescriptions}
              />
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
