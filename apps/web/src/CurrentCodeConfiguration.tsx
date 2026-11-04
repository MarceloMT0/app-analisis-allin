import { number, type ComponentItem, type CurrentComponentConfiguration } from './api';

export function currentFrequency(value: {
  frequency_km: number | null;
  frequency_min_km?: number | null;
  frequency_max_km?: number | null;
  frequency_state?: string;
}) {
  if (value.frequency_km) return `${number(value.frequency_km)} km`;
  if (value.frequency_state === 'variable')
    return `${number(value.frequency_min_km ?? 0)}–${number(value.frequency_max_km ?? 0)} km`;
  return value.frequency_state === 'missing' ? 'Por revisar' : 'Sin frecuencia definida';
}

const states: Record<string, string> = {
  compatible: 'compatibles',
  incompatible: 'incompatibles',
  undefined: 'sin regla definida',
  missing_data: 'pendientes de datos',
  conflict: 'con conflicto',
  not_applicable: 'no aplica',
};

export function CurrentCodeConfiguration({
  item,
  configuration,
}: {
  item: ComponentItem;
  configuration?: CurrentComponentConfiguration | null;
}) {
  return (
    <section className="cw-code-panel" aria-label="Configuración actual">
      <header>
        <h3>Configuración actual</h3>
        <a
          className="text-button"
          target="_blank"
          rel="noopener"
          href={`/app/componentes/controlados?edit_component=${encodeURIComponent(item.effective_component)}&frequencyCode=${encodeURIComponent(item.code)}`}
        >
          Revisar frecuencias ↗
        </a>
      </header>
      <dl className="cw-current-config">
        <div>
          <dt>Frecuencia</dt>
          <dd>
            <strong>{currentFrequency(configuration ?? item)}</strong>
            {configuration && <small>{configuration.frequency_source}</small>}
          </dd>
        </div>
        <div>
          <dt>Compatibilidad</dt>
          <dd>
            {configuration?.variant_name && <strong>{configuration.variant_name}</strong>}
            {configuration?.compatibility_defined ? (
              configuration.alternatives.map((rule, index) => <span key={index}>{rule}</span>)
            ) : (
              <span>Sin regla definida</span>
            )}
            {configuration?.exclusions.map((rule, index) => (
              <small key={index}>No aplica: {rule}</small>
            ))}
          </dd>
        </div>
      </dl>
      {!!configuration?.families.length && (
        <details className="cw-current-families">
          <summary>Ver por familia</summary>
          <ul className="cw-code-plan-list">
            {configuration.families.map((family) => (
              <li key={family.family}>
                <span>
                  <strong>{family.family}</strong>
                  <small>
                    {Object.entries(family.compatibility)
                      .map(([state, count]) => `${count} ${states[state] ?? state}`)
                      .join(' · ')}
                  </small>
                </span>
                <span className="cw-current-family-frequency">
                  <strong>
                    {['incompatible', 'not_applicable'].some(
                      (state) => family.compatibility[state] === family.vehicles,
                    )
                      ? 'No corresponde'
                      : currentFrequency(family)}
                  </strong>
                  <small>{family.frequency_source}</small>
                </span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}
