import { useQuery } from '@tanstack/react-query';
import { appApi, date } from './api';
import type { LiquidHistory, LiquidRow } from './liquidConsumptionApi';
import { liquidDetailRow, liquidHistoryRequest, liquidMonthChoices } from './liquidEvidence';
import { LiquidDetailOverview, LiquidMonthlyHistory } from './LiquidHistoryPanels';
import { LiquidOutputRows } from './LiquidOutputRows';
import { Modal } from './ui';
import './styles/liquid-consumption.css';

export interface LiquidDetailState {
  months: number;
  outputs: boolean;
  offset: number;
  from: string;
  to: string;
}

type ChangeLiquidDetail = (patch: Partial<LiquidDetailState>) => void;
type ShowLiquidOutputs = (from: string, to: string) => void;
const resetEvidence = { outputs: false, offset: 0, from: '', to: '' };

function LiquidHistoryToolbar({
  months,
  onStateChange,
  onRecent,
}: {
  months: number;
  onStateChange: ChangeLiquidDetail;
  onRecent: () => void;
}) {
  return (
    <div className="liquid-toolbar">
      <label>
        Histórico
        <select
          aria-label="Histórico"
          value={months}
          onChange={(event) =>
            onStateChange({ months: Number(event.target.value), ...resetEvidence })
          }
        >
          {liquidMonthChoices.map((months) => (
            <option key={months} value={months}>
              {months} meses
            </option>
          ))}
        </select>
      </label>
      <button type="button" className="button secondary" onClick={onRecent}>
        Ver salidas recientes
      </button>
    </div>
  );
}

function LiquidEvidenceControls({
  padron,
  base,
  windowStart,
  state,
  onStateChange,
  showOutputs,
}: {
  padron: string;
  base: Record<string, string>;
  windowStart: string;
  state: LiquidDetailState;
  onStateChange: ChangeLiquidDetail;
  showOutputs: ShowLiquidOutputs;
}) {
  const { outputs, offset } = state;
  const from = state.from || windowStart;
  const to = state.to || base.date_to;
  return (
    <>
      <button
        type="button"
        className="button secondary"
        onClick={() => {
          if (outputs) onStateChange(resetEvidence);
          else showOutputs(windowStart, base.date_to);
        }}
      >
        {outputs ? 'Ocultar salidas' : 'Salidas de los últimos 15.000 km'}
      </button>
      {outputs && (
        <section aria-label="Salidas del líquido">
          <h3>
            Salidas · {date(from)} – {date(to)}
          </h3>
          <LiquidOutputRows
            padron={padron}
            calculation={base.calculation_id}
            liquid={base.liquid_id}
            unit={base.unit}
            from={from}
            to={to}
            offset={offset}
            onPage={(offset) => onStateChange({ offset })}
          />
        </section>
      )}
    </>
  );
}

export function LiquidDetail({
  padron,
  sites,
  base,
  start,
  onClose,
  row: rankedRow,
  component,
  state,
  onStateChange,
  returnFocusId,
  onRecent,
}: {
  padron: string;
  sites: string[];
  base: Record<string, string>;
  start: string;
  onClose: () => void;
  row?: LiquidRow;
  component?: string;
  state: LiquidDetailState;
  onStateChange: ChangeLiquidDetail;
  returnFocusId?: string;
  onRecent: () => void;
}) {
  function showOutputs(from: string, to: string) {
    onStateChange({ from, to, offset: 0, outputs: true });
  }
  const request = liquidHistoryRequest(base, state.months, sites);
  const history = useQuery({
    staleTime: Infinity,
    queryKey: ['liquid-history', padron, request],
    queryFn: ({ signal }) =>
      appApi<LiquidHistory>(
        '/ficha/consumo-liquidos/padrones/' + encodeURIComponent(padron) + '?' + request,
        { signal },
      ),
  });
  const row = liquidDetailRow(rankedRow, history.data, base.date_to);
  return (
    <Modal
      wide
      open
      title={'Padrón ' + padron + ' · ' + (component || 'Consumo de líquidos')}
      description={row?.family || 'Últimos 15.000 km'}
      onClose={onClose}
      closeOnOutside
      returnFocusId={returnFocusId}
      className="fleet-liquid-detail-dialog"
    >
      <div className="liquid-detail fleet-liquid-detail">
        {row && <LiquidDetailOverview row={row} until={base.date_to} />}
        <LiquidHistoryToolbar
          months={state.months}
          onStateChange={onStateChange}
          onRecent={onRecent}
        />
        <LiquidMonthlyHistory history={history} unit={base.unit} onEvidence={showOutputs} />
        <LiquidEvidenceControls
          padron={padron}
          base={base}
          windowStart={row?.window_start || start}
          state={state}
          onStateChange={onStateChange}
          showOutputs={showOutputs}
        />
      </div>
    </Modal>
  );
}
