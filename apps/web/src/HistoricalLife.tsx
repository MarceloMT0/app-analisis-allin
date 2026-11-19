import { kilometers } from './distanceFormat';
import { number } from './api';
import type { HistoricalQuantityRate, HistoricalSummary } from './historicalLifeApi';
import { Empty } from './ui';
import './historicalLife.css';
const km = (value: number | null) => (value == null ? '—' : `${kilometers(value)} km`);
const quantityNumber = new Intl.NumberFormat('en-US', { maximumFractionDigits: 6 });
const quantityRate = (rate: HistoricalQuantityRate) =>
  rate.rate_per_15000_km == null
    ? 'Historial insuficiente'
    : `${quantityNumber.format(rate.rate_per_15000_km)} ${rate.unit}/15.000 km`;

export function QuantityRates({
  summary,
  minimum,
}: {
  summary: HistoricalSummary;
  minimum: number;
}) {
  return (
    <article className="analysis-panel historical-quantity-panel">
      <header>
        <div>
          <h2>Salida de líquido por recorrido</h2>
          <p>
            Cantidad total ÷ kilómetros válidos × 15.000. Las unidades se calculan por separado.
          </p>
        </div>
      </header>
      {summary.quantity_rates?.length ? (
        <div className="historical-quantity-grid">
          {summary.quantity_rates.map((rate) => (
            <div className="historical-quantity-card" key={rate.unit}>
              <span className="eyebrow">{rate.unit} POR CADA 15.000 KM</span>
              <strong>{quantityRate(rate)}</strong>
              <span>
                {quantityNumber.format(rate.total_quantity)} {rate.unit} ·{' '}
                {km(rate.total_distance_km)}
              </span>
              <small>
                {number(rate.intervals)} intervalos · {number(rate.affected_vehicles)} buses ·
                mínimo {minimum}
              </small>
            </div>
          ))}
        </div>
      ) : (
        <Empty title="Sin cantidades y unidades válidas para calcular la tasa" />
      )}
      <p className="historical-footnote">
        Se suma la cantidad neta de la primera salida de cada intervalo y el recorrido hasta la
        siguiente. Incluye cambios y rellenos; el último evento abierto no cuenta. Es salida de
        almacén por recorrido, no consumo real del motor.
        {summary.quantity_missing_intervals > 0 &&
          ` ${number(summary.quantity_missing_intervals)} intervalos válidos tienen cantidades o unidades incompletas; esas cantidades no entran en la tasa.`}
      </p>
    </article>
  );
}
