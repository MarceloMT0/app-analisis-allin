import { ArrowUpRight } from 'lucide-react';
import { PartsLink } from './FleetPartsNavigation';
import { relatedOutputLocations } from './dataOutputsRead';

export function OutputEntityLinks({
  links,
  componentAction,
}: {
  links: ReturnType<typeof relatedOutputLocations>;
  componentAction: string;
}) {
  return (
    <>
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
    </>
  );
}
