import { ArrowUpRight } from 'lucide-react';
import { PartsLink } from './FleetPartsNavigation';
import { relatedOutputLocations } from './dataOutputsRead';

const presentations = {
  movement: {
    wrapper: 'div',
    className: 'data-output-detail-actions',
    returnKey: 'outputsReturn',
    componentAction: 'Abrir componente',
    requireIdentity: true,
  },
  repetition: {
    wrapper: 'footer',
    className: 'repetitions-actions',
    returnKey: 'repeatedReturn',
    componentAction: 'Configurar componente',
    requireIdentity: false,
  },
} as const;

export function OutputEntityLinks({
  entity,
  calculation,
  returnTo,
  variant = 'movement',
}: {
  entity: Parameters<typeof relatedOutputLocations>[0];
  calculation: string;
  returnTo: string;
  variant?: keyof typeof presentations;
}) {
  const {
    wrapper: Wrapper,
    className,
    returnKey,
    componentAction,
    requireIdentity,
  } = presentations[variant];
  const { padron, component, system } = entity;
  const links = relatedOutputLocations(
    {
      padron: requireIdentity ? padron || null : padron,
      component: component || (requireIdentity ? null : ''),
      system,
    },
    calculation,
    returnKey,
    returnTo,
  );
  return (
    <Wrapper className={className}>
      {links.vehicle && (
        <PartsLink className="button secondary" href={links.vehicle}>
          Abrir ficha del bus <ArrowUpRight size={15} />
        </PartsLink>
      )}
      {links.catalog && (
        <PartsLink className="text-button" href={links.catalog}>
          {componentAction} <ArrowUpRight size={15} />
        </PartsLink>
      )}
    </Wrapper>
  );
}
