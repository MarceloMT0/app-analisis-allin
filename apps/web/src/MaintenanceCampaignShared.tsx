import { Search } from 'lucide-react';
import { number } from './api';
import { fleetPageCaption, fleetPageState } from './listControls';
import { campaignPageSize } from './MaintenanceCampaignRead';
import { searchHint } from './textSearch';

export function CampaignPages({
  offset,
  total,
  busy,
  onChange,
}: {
  offset: number;
  total: number;
  busy: boolean;
  onChange: (value: number) => void;
}) {
  const pages = fleetPageState(total, offset, campaignPageSize, busy);
  return (
    <nav className="campaign-pages" aria-label="Páginas de campañas">
      <span>{fleetPageCaption(pages.range, number(total))}</span>
      <div>
        <button
          className="button secondary"
          disabled={pages.previousDisabled}
          onClick={() => onChange(pages.previous)}
        >
          Anterior
        </button>
        <button
          className="button secondary"
          disabled={pages.nextDisabled}
          onClick={() => onChange(pages.next)}
        >
          Siguiente
        </button>
      </div>
    </nav>
  );
}

export function CampaignSearch({
  label,
  value,
  placeholder,
  maxLength = 200,
  onChange,
}: {
  label: string;
  value: string;
  placeholder: string;
  maxLength?: number;
  onChange: (value: string) => void;
}) {
  return (
    <label className="campaign-search">
      {label}
      <span>
        <Search size={17} />
        <input
          value={value}
          maxLength={maxLength}
          placeholder={placeholder}
          title={searchHint}
          onChange={(event) => onChange(event.target.value)}
        />
      </span>
    </label>
  );
}
