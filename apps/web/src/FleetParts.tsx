import { useMemo, useRef } from 'react';
import { ArrowLeft, ArrowUpRight, Boxes, ChevronLeft, ChevronRight, RefreshCw } from 'lucide-react';
import {
  number,
  type FichaComponentDetail,
  type FichaComponentSummary,
  type FichaComponentVehicle,
} from './api';
import { CodeUsageDetail, ComponentSheetDetail } from './ComponentEvidence';
import { PartsDetailFilters, PartsIndexFilters } from './FleetPartsFilters';
import { PartsLink } from './FleetPartsNavigation';
import { PartsComponentList, PartsVehicleTable } from './FleetPartsTables';
import { FleetPageBar } from './FleetPager';
import {
  partsContextLink,
  partsDetailLocation,
  partsIndexLocation,
  partsPageSize,
  readPartsLocation,
  type PartsLocation,
} from './fleetPartsLocation';
import { updatePartsLocation as update, usePartsRead, usePartsSearch } from './fleetPartsRead';
import { fleetPageCaption, fleetPageState } from './listControls';
import { navigate, useLocation } from './navigation';
import { historicalLifeTitle } from './reorganization';
import { Empty, ErrorBox } from './ui';
import './styles/fleet-parts.css';

type Reader = ReturnType<typeof usePartsRead>;

function Pager({
  offset,
  total,
  busy,
  onChange,
}: {
  offset: number;
  total: number;
  busy: boolean;
  onChange: (offset: number) => void;
}) {
  const state = fleetPageState(total, offset, partsPageSize, busy);
  return (
    <FleetPageBar
      label="Paginación de Estado de piezas"
      caption={fleetPageCaption(state.range, number(total))}
      controls={state}
      showButtons={total > partsPageSize}
      previousIcon={<ChevronLeft size={16} />}
      nextIcon={<ChevronRight size={16} />}
      onChange={onChange}
    />
  );
}

function catalogLocation({ returnTo, component, system }: PartsLocation) {
  return partsContextLink(returnTo, '/app/catalogo/componentes/detalle', {
    entity_component: component,
    entity_system: system,
    section: 'frecuencias',
  });
}

function PartsHeadingActions({
  filters,
  publication,
}: {
  filters: PartsLocation;
  publication: Reader['publication'];
}) {
  const { selected, returnTo, system, component, calculation } = filters;
  const { refresh, blocked, refreshing } = publication;
  return (
    <div className="parts-actions">
      {selected && system && (
        <PartsLink
          className="text-button"
          href={partsContextLink(returnTo, '/app/flota/estado-piezas/historico', {
            component,
            system,
            historyCalculation: calculation,
          })}
        >
          {historicalLifeTitle}
          <ArrowUpRight size={15} />
        </PartsLink>
      )}
      {selected && (
        <PartsLink className="button secondary" href={catalogLocation(filters)}>
          Configurar componente
          <ArrowUpRight size={15} />
        </PartsLink>
      )}
      <button className="button secondary" onClick={() => void refresh()} disabled={blocked}>
        <RefreshCw size={16} className={refreshing ? 'spin' : ''} />
        Actualizar datos
      </button>
    </div>
  );
}

function PartsHeading({
  filters,
  publication,
}: {
  filters: PartsLocation;
  publication: Reader['publication'];
}) {
  const { selected, component, system } = filters;
  return (
    <header className="parts-heading">
      <div className="parts-heading-title">
        <span className="parts-icon">
          <Boxes size={25} />
        </span>
        <div>
          {selected && (
            <PartsLink
              className="text-button parts-back"
              href={partsIndexLocation(window.location.search)}
            >
              <ArrowLeft size={15} />
              Volver a Estado de piezas
            </PartsLink>
          )}
          <h1>{selected ? component : 'Estado de piezas'}</h1>
          <p>
            {selected
              ? system || 'Sin sistema'
              : 'Consulta el último cambio y la vida de cada componente en la flota.'}
          </p>
        </div>
      </div>
      <PartsHeadingActions filters={filters} publication={publication} />
    </header>
  );
}

function PublicationNotice({ publication }: { publication: Reader['publication'] }) {
  if (!publication.newer) return null;
  return (
    <div className="notice parts-new-publication">
      <span>Hay nuevos resultados publicados. Actualiza para consultarlos.</span>
      <button
        className="text-button"
        onClick={() => void publication.refresh()}
        disabled={publication.refreshing}
      >
        Actualizar resultados
      </button>
    </div>
  );
}

function EvidenceActions({ padron, filters }: { padron: string; filters: PartsLocation }) {
  const { returnTo, component, system } = filters;
  const vehicle = partsContextLink(
    returnTo,
    '/app/flota/vehiculos/' + encodeURIComponent(padron),
    {},
  );
  const outputs = partsContextLink(returnTo, '/app/datos/salidas', {
    view: 'componente',
    component,
    system,
    padron,
  });
  return (
    <div className="parts-evidence-actions">
      <PartsLink className="button secondary" href={vehicle}>
        Abrir ficha del bus
        <ArrowUpRight size={15} />
      </PartsLink>
      <PartsLink className="text-button" href={outputs}>
        Historial de salidas
        <ArrowUpRight size={15} />
      </PartsLink>
      <PartsLink className="text-button" href={catalogLocation(filters)}>
        Configurar componente
        <ArrowUpRight size={15} />
      </PartsLink>
    </div>
  );
}

function closeEvidence() {
  update({ pieceVehicle: null }, false);
}

function PartsEvidence({
  filters,
  detail,
  busy,
}: {
  filters: PartsLocation;
  detail?: FichaComponentDetail;
  busy: boolean;
}) {
  if (busy || !detail || !filters.vehicle) return null;
  const item = detail.items.find((row) => row.padron === filters.vehicle);
  if (!item) return null;
  const { component, system, code } = filters;
  const { calculation_id: calculationId, code_descriptions: codeDescriptions } = detail;
  const actions = <EvidenceActions padron={item.padron} filters={filters} />;
  return (
    <VehicleEvidence
      item={item}
      component={component}
      system={system}
      code={code}
      calculationId={calculationId}
      codeDescriptions={codeDescriptions}
      actions={actions}
    />
  );
}

function VehicleEvidence({
  item,
  component,
  system,
  code,
  calculationId,
  codeDescriptions,
  actions,
}: {
  item: FichaComponentVehicle;
  component: string;
  system: string;
  code: string;
  calculationId: string | null;
  codeDescriptions: FichaComponentDetail['code_descriptions'];
  actions: React.ReactNode;
}) {
  if (item.code_usage) {
    return (
      <CodeUsageDetail
        productFirst
        padron={item.padron}
        usage={item.code_usage}
        description={codeDescriptions?.[code]}
        codeDescriptions={codeDescriptions}
        recentContext={{ component, system, calculationId }}
        actions={actions}
        onClose={closeEvidence}
      />
    );
  }
  return (
    <ComponentSheetDetail
      readOnly
      padron={item.padron}
      item={{ component, system, ...item }}
      calculationId={calculationId}
      codeDescriptions={codeDescriptions}
      actions={actions}
      onClose={closeEvidence}
    />
  );
}

function resultCaption(busy: boolean, total: number | undefined, selected: boolean) {
  if (busy) return 'Actualizando resultados…';
  if (total == null) return 'Consultando…';
  const [single, plural] = selected ? ['bus', 'buses'] : ['componente', 'componentes'];
  return `${number(total)} ${total === 1 ? single : plural}`;
}

function EmptyResults({ offset, selected }: { offset: number; selected: boolean }) {
  if (offset > 0) {
    return (
      <Empty title="Esta página no tiene resultados">
        <button className="text-button" onClick={() => update({ offset: '0' }, false)}>
          Volver a la primera página
        </button>
      </Empty>
    );
  }
  return (
    <Empty title={selected ? 'No hay buses con esos filtros' : 'No encontramos componentes'}>
      Prueba otra búsqueda o limpia los filtros.
    </Empty>
  );
}

function openVehicle(padron: string) {
  update({ pieceVehicle: padron }, false, true);
}

function selectedCode(item: FichaComponentSummary, canSearchCodes?: boolean) {
  return canSearchCodes && item.matched_codes?.length === 1 ? item.matched_codes[0] : undefined;
}

function PartsResults({ filters, reader }: { filters: PartsLocation; reader: Reader }) {
  const { result, busy, detail, panel } = reader;
  const { selected, offset, code } = filters;
  if (result.error) return <ErrorBox error={result.error} retry={() => void result.refetch()} />;
  if (result.isPending) return <Empty title="Cargando Estado de piezas…" />;
  if (!result.data?.calculation_id) return <Empty title="Aún no hay resultados publicados" />;
  if (!result.data.items.length) return <EmptyResults offset={offset} selected={selected} />;
  if (selected) {
    return (
      detail && <PartsVehicleTable data={detail} code={code} busy={busy} onOpen={openVehicle} />
    );
  }
  return (
    panel && (
      <PartsComponentList
        data={panel}
        busy={busy}
        onSelect={(item) => {
          const href = partsDetailLocation(
            window.location.search,
            item,
            offset,
            selectedCode(item, panel.code_search_available),
          );
          navigate(href, false);
        }}
      />
    )
  );
}

function PartsContent({
  filters,
  reader,
  search,
  onSearch,
}: {
  filters: PartsLocation;
  reader: Reader;
  search: string;
  onSearch: (value: string) => void;
}) {
  const resultsStart = useRef<HTMLDivElement>(null);
  const { selected, systems, offset } = filters;
  const { result, busy, panel, detail } = reader;

  function movePage(value: number) {
    update({ offset: String(value) }, false);
    requestAnimationFrame(() => {
      const target = resultsStart.current;
      target?.scrollIntoView({ block: 'start' });
      target?.focus({ preventScroll: true });
    });
  }

  return (
    <div className="parts-content">
      {selected ? (
        <PartsDetailFilters data={detail} filters={filters} />
      ) : (
        <PartsIndexFilters data={panel} systems={systems} search={search} onSearch={onSearch} />
      )}
      <div className="results-caption" ref={resultsStart} tabIndex={-1}>
        <strong role="status">{resultCaption(busy, result.data?.total, selected)}</strong>
      </div>
      <PartsResults filters={filters} reader={reader} />
      {detail && selected && (
        <p className="parts-unknown">
          El porcentaje expresa recorrido respecto de la frecuencia publicada.
        </p>
      )}
      {result.data && (
        <Pager offset={offset} total={result.data.total} busy={busy} onChange={movePage} />
      )}
    </div>
  );
}

export default function FleetParts() {
  const location = useLocation();
  const filters = useMemo(() => readPartsLocation(location, window.location.origin), [location]);
  const [search, setSearch] = usePartsSearch(filters);
  const reader = usePartsRead(filters, search !== filters.query);
  return (
    <section className="fleet-parts" aria-label="Estado de piezas">
      <PartsHeading filters={filters} publication={reader.publication} />
      <PublicationNotice publication={reader.publication} />
      <PartsContent filters={filters} reader={reader} search={search} onSearch={setSearch} />
      <PartsEvidence filters={filters} detail={reader.detail} busy={reader.busy} />
    </section>
  );
}
