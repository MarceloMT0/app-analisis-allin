import { RefreshCw, type LucideIcon } from 'lucide-react';
import { requestNavigation } from './navigationBlocker';

export function AlertPageHeading({
  icon: Icon,
  title,
  description,
  busy,
  onRefresh,
}: {
  icon: LucideIcon;
  title: string;
  description: string;
  busy: boolean;
  onRefresh: () => void;
}) {
  return (
    <header className="page-heading">
      <div className="page-title-group">
        <span className="page-title-icon">
          <Icon size={26} aria-hidden="true" />
        </span>
        <div>
          <h1>{title}</h1>
          <p>{description}</p>
        </div>
      </div>
      <button
        className="button secondary"
        disabled={busy}
        onClick={() => requestNavigation(onRefresh)}
      >
        <RefreshCw size={18} aria-hidden="true" /> Actualizar datos
      </button>
    </header>
  );
}
