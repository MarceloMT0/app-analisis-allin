import { useEffect, useRef } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api, type ComponentDetail } from './api';
import { navigate, useLocation } from './navigation';
import { observationReturn } from './catalogObservations';
import { ErrorBox } from './ui';
import './styles/catalog-observations.css';

export function CatalogObservationContext() {
  const location = useLocation();
  const params = new URL(location, window.location.origin).searchParams;
  const code = params.get('reviewCode') ?? '';
  const kind = params.get('reviewIssue');
  const family = params.get('reviewFamily') ?? '';
  const activity = params.get('reviewActivity') ?? '';
  const detail = useQuery({
    queryKey: ['component-detail', code],
    queryFn: ({ signal }) =>
      api<ComponentDetail>(`/componentes/${encodeURIComponent(code)}`, { signal }),
    enabled: Boolean(code),
  });
  const panel = useRef<HTMLElement>(null);
  useEffect(() => {
    if (code) panel.current?.focus({ preventScroll: true });
  }, [code, kind, family, activity]);
  if (!code) return null;
  const observation = detail.data?.item.observations?.find(
    (value) => value.kind === kind && value.family === family && value.activity === activity,
  );
  const origin = observationReturn(params.get('reviewReturn'));
  const item = detail.data?.item;
  const plan =
    location.startsWith('/app/mantenimiento/planes') ||
    location.startsWith('/app/componentes/planes');
  const frequency = observation?.kind.startsWith('frequency_');
  const rules = new URLSearchParams({
    entity_component: item?.effective_component ?? '',
    entity_system: item?.effective_system ?? '',
    section: 'frecuencias',
    reviewCode: code,
    reviewIssue: kind ?? '',
    reviewFamily: family,
    reviewActivity: activity,
    ...(origin ? { reviewReturn: origin } : {}),
  });
  return (
    <section
      className="catalog-observation-context"
      aria-label="Observación a revisar"
      tabIndex={-1}
      ref={panel}
    >
      <strong>Observación del código {code}</strong>
      {detail.isPending ? (
        <p role="status">Consultando la observación…</p>
      ) : detail.error ? (
        <ErrorBox error={detail.error} retry={() => void detail.refetch()} />
      ) : (
        <>
          <p>{observation?.message ?? 'Esta observación ya no aparece en el catálogo actual.'}</p>
          {family && (
            <p className="cw-caption">
              {family}
              {activity ? ` · ${activity}` : ''}
            </p>
          )}
          {frequency && plan && (
            <p className="cw-caption">
              El problema está en el plan importado. Aquí puedes revisar sus actividades y
              frecuencias; la frecuencia operativa se gestiona en Componentes.
            </p>
          )}
        </>
      )}
      {Boolean(observation?.padrons?.length) && (
        <label className="catalog-observation-vehicle">
          Vehículo con datos pendientes
          <select
            value={params.get('reviewPadron') ?? observation?.padrons?.[0] ?? ''}
            onChange={(event) => {
              const target = new URLSearchParams(params);
              target.set('vehicleSection', 'technical');
              target.set('reviewPadron', event.target.value);
              navigate(
                `/app/flota/vehiculos/${encodeURIComponent(event.target.value)}?${target}`,
                false,
              );
            }}
          >
            {observation?.padrons?.map((padron) => (
              <option key={padron} value={padron}>
                {padron}
              </option>
            ))}
          </select>
        </label>
      )}
      <div className="catalog-observation-actions">
        {origin && (
          <a
            href={origin}
            onClick={(event) => {
              if (!event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey) {
                event.preventDefault();
                navigate(origin, false);
              }
            }}
          >
            Volver a Con observaciones
          </a>
        )}
        {frequency && plan && item?.effective_component && item.effective_system && (
          <a
            href={`/app/catalogo/componentes/detalle?${rules}`}
            onClick={(event) => {
              if (!event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey) {
                event.preventDefault();
                navigate(`/app/catalogo/componentes/detalle?${rules}`, false);
              }
            }}
          >
            Editar frecuencias del componente
          </a>
        )}
      </div>
    </section>
  );
}
