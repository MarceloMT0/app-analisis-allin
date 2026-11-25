import type { ComponentProps } from 'react';
import { ArrowLeft } from 'lucide-react';
import { navigate, useLocation } from './navigation';
import { safeReturnLocation } from './returnLocation';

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

const partsPath = /^\/app\/flota\/estado-piezas(?:\/|$)/;
const vehiclePath = /^\/app\/flota\/vehiculos\//;
const schedulePath = /^\/app\/mantenimiento\/programacion/;

export function safePartsReturn(value: string | null) {
  return safeReturnLocation(value, partsPath, window.location.origin);
}

const links: {
  key: string;
  target: RegExp;
  hidden?: RegExp;
  shown?: RegExp;
  label?: string;
  text: string;
}[] = [
  {
    key: 'partsReturn',
    target: partsPath,
    label: 'Regresar a Estado de piezas',
    text: 'Volver a Estado de piezas',
  },
  {
    key: 'vehicleReturn',
    target: /^\/app\/flota\/vehiculos\/[^/]+$/,
    hidden: vehiclePath,
    label: 'Regresar a la ficha del bus',
    text: 'Volver a la ficha del bus',
  },
  {
    key: 'scheduleReturn',
    target: /^\/app\/mantenimiento\/programacion(?:\/demanda)?$/,
    hidden: schedulePath,
    label: 'Regresar a Programación',
    text: 'Volver a Programación',
  },
  {
    key: 'workReturn',
    target: /^\/app\/mantenimiento\/trabajos$/,
    label: 'Regresar a Trabajos',
    text: 'Volver a Trabajos',
  },
  {
    key: 'campaignReturn',
    target: /^\/app\/mantenimiento\/campanas$/,
    label: 'Regresar a la campaña',
    text: 'Volver a la campaña',
  },
  {
    key: 'planReturn',
    target: /^\/app\/mantenimiento\/planes$/,
    label: 'Regresar al plan preventivo',
    text: 'Volver al plan preventivo',
  },
  {
    key: 'outputsReturn',
    target: /^\/app\/datos\/salidas$/,
    label: 'Regresar a las salidas',
    text: 'Volver a Salidas ERP',
  },
  {
    key: 'repeatedReturn',
    target: /^\/app\/datos\/salidas\/repeticiones$/,
    label: 'Regresar a las repeticiones',
    text: 'Volver a Repeticiones',
  },
  {
    key: 'mileageReturn',
    target: /^\/app\/(?:datos|analisis)\/kilometraje$/,
    shown: /^\/app\/(?:flota|ficha)\/vehiculos\/[^/]+$/,
    label: 'Regresar a Kilometraje',
    text: 'Volver a Kilometraje',
  },
  {
    key: 'analysisReturn',
    target: /^\/app\/datos\/panel$/,
    label: 'Regresar al Panel de análisis',
    text: 'Volver al Panel de análisis',
  },
  {
    key: 'stockReturn',
    target: /^\/app\/datos\/stock$/,
    text: 'Volver a Stock y cobertura',
  },
  {
    key: 'alertsReturn',
    target: /^\/app\/alertas\/bandeja$/,
    hidden: /^\/app\/alertas\//,
    label: 'Regresar a Alertas',
    text: 'Volver a Alertas',
  },
];

export function ContextReturns() {
  const { pathname, searchParams } = new URL(useLocation(), window.location.origin);
  return links.map(({ key, target, hidden = target, shown, label, text }) => {
    if (hidden.test(pathname) || (shown && !shown.test(pathname))) return null;
    const href = safeReturnLocation(searchParams.get(key), target, window.location.origin);
    if (!href) return null;
    const content = (
      <>
        <ArrowLeft size={16} /> {text}
      </>
    );
    return label ? (
      <nav key={key} className="parts-return" aria-label={label}>
        <PartsLink className="text-button" href={href}>
          {content}
        </PartsLink>
      </nav>
    ) : (
      <PartsLink key={key} className="context-back" href={href}>
        {content}
      </PartsLink>
    );
  });
}
