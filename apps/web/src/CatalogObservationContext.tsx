import { useEffect, useRef } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api, type CatalogObservation, type ComponentDetail, type ComponentItem } from './api';
import { navigate, useLocation } from './navigation';
import { observationReturn } from './catalogObservations';
import { PartsLink } from './FleetPartsNavigation';
import { ErrorBox } from './ui';
import './styles/catalog-observations.css';

function observationReviewAddress(location: string) {
  const { pathname, searchParams: params } = new URL(location, window.location.origin);
  return {
    code: params.get('reviewCode') ?? '',
    kind: params.get('reviewIssue'),
    family: params.get('reviewFamily') ?? '',
    activity: params.get('reviewActivity') ?? '',
    origin: observationReturn(params.get('reviewReturn')),
    plan:
      pathname.startsWith('/app/mantenimiento/planes') ||
      pathname.startsWith('/app/componentes/planes'),
    params,
  };
}

type ObservationAddress = ReturnType<typeof observationReviewAddress>;

function useObservationDetails(code: string) {
  return useQuery({
    queryKey: ['component-detail', code],
    queryFn: ({ signal }) =>
      api<ComponentDetail>(`/componentes/${encodeURIComponent(code)}`, { signal }),
  });
}

function currentObservation(item: ComponentItem | undefined, address: ObservationAddress) {
  const { kind, family, activity } = address;
  return item?.observations?.find(
    (value) => value.kind === kind && value.family === family && value.activity === activity,
  );
}

function ObservationExplanation({
  details,
  observation,
  family,
  activity,
  plan,
}: {
  details: ReturnType<typeof useObservationDetails>;
  observation?: CatalogObservation;
  family: string;
  activity: string;
  plan: boolean;
}) {
  if (details.isPending) return <p role="status">Consultando la observación…</p>;
  if (details.error) return <ErrorBox error={details.error} retry={() => void details.refetch()} />;
  return (
    <>
      <p>{observation?.message ?? 'Esta observación ya no aparece en el catálogo actual.'}</p>
      {family && (
        <p className="cw-caption">
          {family}
          {activity ? ` · ${activity}` : ''}
        </p>
      )}
      {plan && (
        <p className="cw-caption">
          El problema está en el plan importado. Aquí puedes revisar sus actividades y frecuencias;
          la frecuencia operativa se gestiona en Componentes.
        </p>
      )}
    </>
  );
}

function ObservationVehiclePicker({
  params,
  padrons,
}: {
  params: URLSearchParams;
  padrons?: string[];
}) {
  if (!padrons?.length) return null;
  function openVehicle(padron: string) {
    const target = new URLSearchParams(params);
    target.set('vehicleSection', 'technical');
    target.set('reviewPadron', padron);
    navigate(`/app/flota/vehiculos/${encodeURIComponent(padron)}?${target}`, false);
  }
  return (
    <label className="catalog-observation-vehicle">
      Vehículo con datos pendientes
      <select
        value={params.get('reviewPadron') ?? padrons[0]}
        onChange={(event) => openVehicle(event.target.value)}
      >
        {padrons.map((padron) => (
          <option key={padron} value={padron}>
            {padron}
          </option>
        ))}
      </select>
    </label>
  );
}

function frequencyReviewTarget(item: ComponentItem | undefined, address: ObservationAddress) {
  if (!item?.effective_component || !item.effective_system) return null;
  const params = new URLSearchParams({
    entity_component: item.effective_component,
    entity_system: item.effective_system,
    section: 'frecuencias',
    reviewCode: address.code,
    reviewIssue: address.kind ?? '',
    reviewFamily: address.family,
    reviewActivity: address.activity,
  });
  if (address.origin) params.set('reviewReturn', address.origin);
  return `/app/catalogo/componentes/detalle?${params}`;
}

function ObservationReviewActions({
  origin,
  frequencyTarget,
}: {
  origin: string | null;
  frequencyTarget: string | null;
}) {
  return (
    <div className="catalog-observation-actions">
      {origin && <PartsLink href={origin}>Volver a Con observaciones</PartsLink>}
      {frequencyTarget && (
        <PartsLink href={frequencyTarget}>Editar frecuencias del componente</PartsLink>
      )}
    </div>
  );
}

function ObservationReview({ address }: { address: ObservationAddress }) {
  const { code, kind, family, activity, origin, params } = address;
  const details = useObservationDetails(code);
  const panel = useRef<HTMLElement>(null);
  useEffect(() => {
    panel.current?.focus({ preventScroll: true });
  }, [code, kind, family, activity]);
  const item = details.data?.item;
  const observation = currentObservation(item, address);
  const frequencyPlan = address.plan && Boolean(observation?.kind.startsWith('frequency_'));
  return (
    <section
      className="catalog-observation-context"
      aria-label="Observación a revisar"
      tabIndex={-1}
      ref={panel}
    >
      <strong>Observación del código {code}</strong>
      <ObservationExplanation
        details={details}
        observation={observation}
        family={family}
        activity={activity}
        plan={frequencyPlan}
      />
      <ObservationVehiclePicker params={params} padrons={observation?.padrons} />
      <ObservationReviewActions
        origin={origin}
        frequencyTarget={frequencyPlan ? frequencyReviewTarget(item, address) : null}
      />
    </section>
  );
}

export function CatalogObservationContext() {
  const address = observationReviewAddress(useLocation());
  return address.code ? <ObservationReview address={address} /> : null;
}
