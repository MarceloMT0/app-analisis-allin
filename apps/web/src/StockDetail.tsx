import { useQuery, type UseQueryResult } from '@tanstack/react-query';
import { appApi, date } from './api';
import { MultiSelectFilter } from './MultiSelectFilter';
import { useLocation, useQueryDraft } from './navigation';
import {
  type StockOptions,
  type StockPage,
  type StockRow,
  stockNumber as numeric,
  stockReviewReasons as reasons,
} from './stockData';
import { stockOffset, updateStock } from './StockQuery';
import { StockPager } from './StockResults';
import { stockSiteLabel } from './stockWarehouses';
import { searchHint } from './textSearch';
import { Empty, ErrorBox, Modal } from './ui';

const details = {
  needs: { label: 'Necesidades previstas', offset: 'needsOffset', endpoint: 'necesidades' },
  positions: { label: 'Existencias por sede', offset: 'positionsOffset', endpoint: 'posiciones' },
  alternatives: {
    label: 'Alternativas compatibles',
    offset: 'alternativesOffset',
    endpoint: 'alternativas',
  },
};
type DetailPart = keyof typeof details;

function detailPart(value: string | null): DetailPart {
  if (value === 'positions' || value === 'alternatives') return value;
  return 'needs';
}

function applyPadron(value: string) {
  updateStock({ stockPadron: value, needsOffset: null }, false, true);
}

function closeDetail() {
  updateStock({
    stockProduct: null,
    stockUnit: null,
    needsOffset: null,
    positionsOffset: null,
    alternativesOffset: null,
  });
}

function stockDetailKeys(common: string, code: string, unit: string, params: URLSearchParams) {
  const selected = new URLSearchParams(common);
  selected.set('code', code);
  selected.set('unit', unit);
  const key = selected.toString();
  const part = detailPart(params.get('stockDetailTab'));
  const offset = stockOffset(params.get(details[part].offset));
  const appliedPadron = params.get('stockPadron') || '';
  const families = params.getAll('stockFamily');
  selected.set('offset', String(offset));
  if (part === 'needs') {
    selected.set('query_padron', appliedPadron);
    families.forEach((family) => selected.append('family', family));
  }
  return { key, page: selected.toString(), part, offset, appliedPadron, families };
}

const soles = new Intl.NumberFormat('es-PE', { style: 'currency', currency: 'PEN' });
const issueLabels = (issues?: string[]) =>
  issues?.map((issue) => reasons[issue] || issue).join(' · ');

function DetailFigures({ row }: { row: StockRow }) {
  const shortage = Number(row.shortage) > 0;
  return (
    <>
      <div className="stock-detail-figures">
        <div>
          <span>Previsto</span>
          <strong>
            {numeric(row.prepare)} <small>{row.unit}</small>
          </strong>
          {row.partial && <small>Demanda parcial</small>}
        </div>
        <div>
          <span>Stock observado</span>
          <strong>
            {numeric(row.stock)} <small>{row.stock != null ? row.unit : ''}</small>
          </strong>
        </div>
        <div>
          <span>{shortage ? 'Faltante' : 'Remanente respecto al horizonte'}</span>
          <strong className={shortage ? 'stock-shortage' : ''}>
            {numeric(shortage ? row.shortage : row.remaining)} <small>{row.unit}</small>
          </strong>
        </div>
      </div>
      {row.shortage_cost != null && (
        <p>Costo referencial conocido del faltante: {soles.format(Number(row.shortage_cost))}</p>
      )}
      {!!row.issues?.length && <p className="notice">{issueLabels(row.issues)}</p>}
    </>
  );
}

function DetailProduct({ result }: { result: UseQueryResult<{ item: StockRow }> }) {
  if (result.isError) return <ErrorBox error={result.error} retry={() => void result.refetch()} />;
  if (result.isPending) return <Empty title="Consultando producto…" />;
  return <DetailFigures row={result.data.item} />;
}

function DetailTabs({ part }: { part: DetailPart }) {
  return (
    <nav className="stock-tabs" aria-label="Detalle de stock">
      {Object.entries(details).map(([value, detail]) => (
        <button
          key={value}
          className={part === value ? 'active' : ''}
          onClick={() => updateStock({ stockDetailTab: value })}
        >
          {detail.label}
        </button>
      ))}
    </nav>
  );
}

function NeedFilters({
  metadata,
  padron,
  setPadron,
  families,
}: {
  metadata: StockOptions;
  padron: string;
  setPadron: (value: string) => void;
  families: string[];
}) {
  return (
    <div className="stock-detail-filters">
      <label>
        Buscar padrón
        <input
          value={padron}
          onChange={(event) => setPadron(event.target.value)}
          placeholder="Padrón…"
          title={searchHint}
        />
      </label>
      <MultiSelectFilter
        label="Familia"
        emptyLabel="Todas"
        options={(metadata.families || []).map((family) => ({ value: family, label: family }))}
        selected={families}
        onChange={(values) => updateStock({ stockFamily: values, needsOffset: null })}
      />
      <small>El saldo superior corresponde a toda la demanda.</small>
    </div>
  );
}

type DetailRowProps = { row: StockRow; metadata: StockOptions; origin: string; code: string };

function needOrigin(origin?: string) {
  if (origin === 'padron') return 'Historial del padrón';
  if (origin === 'flota') return 'Historial de la flota';
  return origin;
}

function NeedRow({ row, metadata, origin }: DetailRowProps) {
  return (
    <>
      <div>
        <a
          href={`/app/flota/vehiculos/${encodeURIComponent(row.padron || '')}?${origin}&vehicleCalculation=${metadata.preventive_calculation_id}`}
        >
          <strong>Padrón {row.padron}</strong>
        </a>
        <small>
          {row.family} · {row.maintenance || 'Histórico adicional'}
        </small>
        <small>
          MP: {numeric(row.preventive_quantity)} · Adicional: {numeric(row.additional_quantity)}{' '}
          {row.unit}
        </small>
      </div>
      <div>
        <strong>
          {numeric(row.total_quantity)} {row.unit}
        </strong>
        <small>{needOrigin(row.origin)}</small>
      </div>
    </>
  );
}

function PositionRow({ row, metadata, code }: DetailRowProps) {
  return (
    <>
      <div>
        <strong>
          {stockSiteLabel(row.warehouse || '', metadata.warehouse_sites) || 'Sin sede'}
        </strong>
        <small>Fila {row.row_number}</small>
        {row.source_code && row.source_code !== code && (
          <small>Producto en origen: {row.source_code}</small>
        )}
        <small>{issueLabels(row.issues)}</small>
      </div>
      <strong>
        {numeric(row.quantity)} {row.source_unit}
      </strong>
    </>
  );
}

function AlternativeRow({ row }: DetailRowProps) {
  return (
    <>
      <div>
        <strong>{row.description}</strong>
        <small>
          {row.code} · {row.condition}
        </small>
        <small>Compatible con padrones: {row.compatible_buses?.join(', ')}</small>
      </div>
      <strong>
        {numeric(row.stock)} {row.unit}
      </strong>
    </>
  );
}

const detailRows = { needs: NeedRow, positions: PositionRow, alternatives: AlternativeRow };

function DetailPage({
  rows,
  part,
  offset,
  ...rowProps
}: Omit<DetailRowProps, 'row'> & {
  rows: UseQueryResult<StockPage>;
  part: DetailPart;
  offset: number;
}) {
  if (rows.isError) return <ErrorBox error={rows.error} retry={() => void rows.refetch()} />;
  if (rows.isPending) return <Empty title="Consultando detalle…" />;
  const Row = detailRows[part];
  return (
    <>
      <div className="stock-detail-rows">
        {rows.data.items.length ? (
          rows.data.items.map((row, index) => (
            <div className="stock-detail-row" key={index}>
              <Row row={row} {...rowProps} />
            </div>
          ))
        ) : (
          <Empty title="Sin coincidencias" />
        )}
      </div>
      <StockPager
        total={rows.data.total}
        at={offset}
        size={25}
        busy={rows.isFetching}
        onChange={(value) => updateStock({ [details[part].offset]: String(value) })}
      />
    </>
  );
}

function sourceScope({ scope, warehouse_sites }: StockOptions) {
  if (scope?.kind === 'all') return 'Todas las sedes, reporte completo';
  if (scope?.kind === 'warehouse')
    return `Sede ${stockSiteLabel(scope.warehouse || '', warehouse_sites)}, completo`;
  return 'Parcial';
}

function DetailSource({ metadata, code, origin }: Omit<DetailRowProps, 'row'>) {
  return (
    <>
      <details className="stock-source">
        <summary>Detalle de la fuente</summary>
        <p>
          Stock: {date(metadata.captured_at || '')} · Demanda al {date(metadata.cutoff || '')}
        </p>
        <p>Alcance: {sourceScope(metadata)}</p>
      </details>
      <footer className="stock-actions">
        <a
          className="link-button"
          href={`/app/catalogo/codigos/${encodeURIComponent(code)}?${origin}`}
        >
          Abrir código en Catálogo
        </a>
        <a
          className="link-button"
          href={`/app/mantenimiento/programacion?${origin}&scheduleCalculation=${metadata.preventive_calculation_id}`}
        >
          Abrir Programación
        </a>
      </footer>
    </>
  );
}

function productDescription(code: string, row?: StockRow) {
  return `${code} · ${row?.component || ''}${row?.system ? ' · ' + row.system : ''}`;
}

export function StockDetail({
  common,
  code,
  unit,
  metadata,
  returnFocusId,
}: {
  common: string;
  code: string;
  unit: string;
  metadata: StockOptions;
  returnFocusId: string;
}) {
  const location = useLocation();
  const params = new URL(location, window.location.origin).searchParams;
  const { key, page, part, offset, appliedPadron, families } = stockDetailKeys(
    common,
    code,
    unit,
    params,
  );
  const [padron, setPadron] = useQueryDraft(appliedPadron, applyPadron);
  const product = useQuery({
    queryKey: ['stock-detail', key],
    queryFn: ({ signal }) => appApi<{ item: StockRow }>('/stock/detalle?' + key, { signal }),
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  });
  const endpoint = details[part].endpoint;
  const rows = useQuery({
    queryKey: ['stock-detail-page', endpoint, page],
    queryFn: ({ signal }) => appApi<StockPage>(`/stock/detalle/${endpoint}?${page}`, { signal }),
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  });
  const origin = new URLSearchParams({ stockReturn: location }).toString();
  const row = product.data?.item;
  return (
    <Modal
      open
      wide
      returnFocusId={returnFocusId}
      closeOnOutside
      title={row?.description || code}
      description={productDescription(code, row)}
      onClose={closeDetail}
    >
      <div className="stock-detail">
        <DetailProduct result={product} />
        <DetailTabs part={part} />
        {part === 'needs' && (
          <NeedFilters
            metadata={metadata}
            padron={padron}
            setPadron={setPadron}
            families={families}
          />
        )}
        {part === 'alternatives' && (
          <p className="stock-muted">
            Disponibilidad compartida. Estas alternativas no se asignan ni descuentan del faltante.
          </p>
        )}
        <DetailPage
          rows={rows}
          part={part}
          offset={offset}
          code={code}
          origin={origin}
          metadata={metadata}
        />
        <DetailSource code={code} origin={origin} metadata={metadata} />
      </div>
    </Modal>
  );
}
