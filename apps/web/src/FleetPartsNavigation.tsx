import type { ComponentProps } from 'react';
import { ArrowLeft } from 'lucide-react';
import { navigate, useLocation } from './navigation';

export function PartsLink({ href = '', onClick, ...props }: ComponentProps<'a'>) {
  return (
    <a
      {...props}
      href={href}
      onClick={(event) => {
        onClick?.(event);
        if (
          event.defaultPrevented ||
          event.ctrlKey ||
          event.metaKey ||
          event.shiftKey ||
          event.altKey
        )
          return;
        event.preventDefault();
        navigate(href, false);
      }}
    />
  );
}
export function AnalysisDashboardReturn() {
  const location = useLocation();
  const url = new URL(location, window.location.origin);
  const target = url.searchParams.get('analysisReturn');
  if (
    url.pathname === '/app/datos/panel' ||
    !target ||
    !/^\/app\/datos\/panel(?:\?|$)/.test(target) ||
    /[\\\r\n]/.test(target)
  )
    return null;
  return (
    <nav className="parts-return" aria-label="Regresar al Panel de análisis">
      <PartsLink className="text-button" href={target}>
        <ArrowLeft size={16} /> Volver al Panel de análisis
      </PartsLink>
    </nav>
  );
}
export function safePartsReturn(value: string | null) {
  return value &&
    /^\/app\/flota\/estado-piezas(?:[/?]|$)/.test(value) &&
    !value.includes('://') &&
    !value.includes('\\')
    ? value
    : null;
}
export function FleetPartsReturn() {
  const location = useLocation();
  const url = new URL(location, window.location.origin);
  const target = safePartsReturn(url.searchParams.get('partsReturn'));
  if (!target || url.pathname.startsWith('/app/flota/estado-piezas')) return null;
  return (
    <nav className="parts-return" aria-label="Regresar a Estado de piezas">
      <PartsLink className="text-button" href={target}>
        <ArrowLeft size={16} /> Volver a Estado de piezas
      </PartsLink>
    </nav>
  );
}

export function FleetVehicleReturn() {
  const location = useLocation();
  const url = new URL(location, window.location.origin);
  const value = url.searchParams.get('vehicleReturn');
  const target =
    value &&
    /^\/app\/flota\/vehiculos\/[^/?]+(?:\?|$)/.test(value) &&
    !value.includes('://') &&
    !value.includes('\\')
      ? value
      : null;
  if (!target || url.pathname.startsWith('/app/flota/vehiculos/')) return null;
  return (
    <nav className="parts-return" aria-label="Regresar a la ficha del bus">
      <PartsLink className="text-button" href={target}>
        <ArrowLeft size={16} /> Volver a la ficha del bus
      </PartsLink>
    </nav>
  );
}

export function MaintenanceScheduleReturn() {
  const location = useLocation();
  const url = new URL(location, window.location.origin);
  const value = url.searchParams.get('scheduleReturn');
  const target =
    value &&
    /^\/app\/mantenimiento\/programacion(?:\/demanda)?(?:\?|$)/.test(value) &&
    !value.includes('://') &&
    !value.includes('\\')
      ? value
      : null;
  if (!target || url.pathname.startsWith('/app/mantenimiento/programacion')) return null;
  return (
    <nav className="parts-return" aria-label="Regresar a Programación">
      <PartsLink className="text-button" href={target}>
        <ArrowLeft size={16} /> Volver a Programación
      </PartsLink>
    </nav>
  );
}

export function MaintenanceWorkReturn() {
  const location = useLocation();
  const url = new URL(location, window.location.origin);
  const value = url.searchParams.get('workReturn');
  const target =
    value &&
    /^\/app\/mantenimiento\/trabajos(?:\?|$)/.test(value) &&
    !value.includes('://') &&
    !value.includes('\\')
      ? value
      : null;
  if (!target || url.pathname === '/app/mantenimiento/trabajos') return null;
  return (
    <nav className="parts-return" aria-label="Regresar a Trabajos">
      <PartsLink className="text-button" href={target}>
        <ArrowLeft size={16} /> Volver a Trabajos
      </PartsLink>
    </nav>
  );
}

export function MaintenanceCampaignReturn() {
  const location = useLocation();
  const url = new URL(location, window.location.origin);
  const value = url.searchParams.get('campaignReturn');
  const target =
    value &&
    /^\/app\/mantenimiento\/campanas(?:\?|$)/.test(value) &&
    !value.includes('://') &&
    !value.includes('\\')
      ? value
      : null;
  if (!target || url.pathname === '/app/mantenimiento/campanas') return null;
  return (
    <nav className="parts-return" aria-label="Regresar a la campaña">
      <PartsLink className="text-button" href={target}>
        <ArrowLeft size={16} />
        Volver a la campaña
      </PartsLink>
    </nav>
  );
}

export function MaintenancePlanReturn() {
  const location = useLocation();
  const url = new URL(location, window.location.origin);
  const value = url.searchParams.get('planReturn');
  const target =
    value &&
    /^\/app\/mantenimiento\/planes(?:\?|$)/.test(value) &&
    !value.includes('://') &&
    !value.includes('\\')
      ? value
      : null;
  if (!target || url.pathname === '/app/mantenimiento/planes') return null;
  return (
    <nav className="parts-return" aria-label="Regresar al plan preventivo">
      <PartsLink className="text-button" href={target}>
        <ArrowLeft size={16} />
        Volver al plan preventivo
      </PartsLink>
    </nav>
  );
}

export function DataOutputsReturn() {
  const location = useLocation(),
    url = new URL(location, window.location.origin);
  const value = url.searchParams.get('outputsReturn');
  const target =
    value &&
    /^\/app\/datos\/salidas(?:\?|$)/.test(value) &&
    !value.includes('://') &&
    !value.includes('\\')
      ? value
      : null;
  if (!target || url.pathname === '/app/datos/salidas') return null;
  return (
    <nav className="parts-return" aria-label="Regresar a las salidas">
      <PartsLink className="text-button" href={target}>
        <ArrowLeft size={16} />
        Volver a Salidas ERP
      </PartsLink>
    </nav>
  );
}

export function RepeatedOutputsReturn() {
  const location = useLocation(),
    url = new URL(location, window.location.origin);
  const value = url.searchParams.get('repeatedReturn');
  const target =
    value &&
    /^\/app\/datos\/salidas\/repeticiones(?:\?|$)/.test(value) &&
    !value.includes('://') &&
    !value.includes('\\')
      ? value
      : null;
  if (!target || url.pathname === '/app/datos/salidas/repeticiones') return null;
  return (
    <nav className="parts-return" aria-label="Regresar a las repeticiones">
      <PartsLink className="text-button" href={target}>
        <ArrowLeft size={16} />
        Volver a Repeticiones
      </PartsLink>
    </nav>
  );
}

export function MileageReturn() {
  const url = new URL(useLocation(), window.location.origin);
  const target = url.searchParams.get('mileageReturn');
  if (
    !target ||
    !/^\/app\/(?:datos|analisis)\/kilometraje(?:\?|$)/.test(target) ||
    target.includes('://') ||
    target.includes('\\') ||
    !/^\/app\/(?:flota|ficha)\/vehiculos\/[^/]+$/.test(url.pathname)
  )
    return null;
  return (
    <nav className="parts-return" aria-label="Regresar a Kilometraje">
      <PartsLink className="text-button" href={target}>
        <ArrowLeft size={16} />
        Volver a Kilometraje
      </PartsLink>
    </nav>
  );
}
