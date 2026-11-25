import { updateDetailQuery, useViewState } from './navigation';
import { parseScheduleDemandProduct } from './scheduleDemandProduct';
import type { DemandNeed, DemandProduct, DemandScope } from './scheduleDemandReader';
import { DemandResults, useDemandPage } from './ScheduleDemandResults';
import { DemandNeedRow, DemandProductRow, UnresolvedNeedRow } from './ScheduleDemandRows';

type DemandReaderProps = { scope: DemandScope; onOpen: (padron: string) => void };

function DemandBreakdown({
  scope,
  onOpen,
  product,
}: DemandReaderProps & { product: DemandProduct }) {
  const [offset, onPage] = useViewState('demandBreakdownOffset', 0);
  const query = useDemandPage<DemandNeed>(
    scope,
    { kind: 'breakdown', code: product.code, unit: product.unit },
    offset,
  );
  return (
    <div className="schedule-demand-breakdown">
      <DemandResults query={query} kind="breakdown" offset={offset} onPage={onPage}>
        {(items) =>
          items.map((need) => <DemandNeedRow key={need.need_id} need={need} onOpen={onOpen} />)
        }
      </DemandResults>
    </div>
  );
}

function ProductHeadings() {
  return (
    <div className="schedule-demand-header" aria-hidden="true">
      <span>Producto / código</span>
      <span>Cantidad</span>
      <span>Alcance</span>
      <span>Costo conocido</span>
      <span />
    </div>
  );
}

export function DemandProducts({ scope, onOpen, search }: DemandReaderProps & { search: string }) {
  const [offset, onPage] = useViewState('demandProductOffset', 0);
  const [selectedKey] = useViewState<string | null>('demandProduct', null);
  const selected = parseScheduleDemandProduct(selectedKey);
  const query = useDemandPage<DemandProduct>(scope, { kind: 'products', query: search }, offset);
  return (
    <DemandResults query={query} kind="products" offset={offset} onPage={onPage}>
      {(items) => (
        <>
          <ProductHeadings />
          {items.map((product) => {
            const key = JSON.stringify({ code: product.code, unit: product.unit });
            const open = selected?.code === product.code && selected.unit === product.unit;
            return (
              <DemandProductRow
                key={key}
                product={product}
                expanded={open}
                toggle={() =>
                  updateDetailQuery({
                    demandProduct: open ? null : key,
                    demandBreakdownOffset: null,
                  })
                }
              >
                {open && <DemandBreakdown scope={scope} product={product} onOpen={onOpen} />}
              </DemandProductRow>
            );
          })}
        </>
      )}
    </DemandResults>
  );
}

export function DemandUnresolved({
  scope,
  onOpen,
  search,
}: DemandReaderProps & { search: string }) {
  const [offset, onPage] = useViewState('demandUnresolvedOffset', 0);
  const query = useDemandPage<DemandNeed>(scope, { kind: 'unresolved', query: search }, offset);
  return (
    <DemandResults query={query} kind="unresolved" offset={offset} onPage={onPage}>
      {(items) =>
        items.map((need) => <UnresolvedNeedRow key={need.need_id} need={need} onOpen={onOpen} />)
      }
    </DemandResults>
  );
}
