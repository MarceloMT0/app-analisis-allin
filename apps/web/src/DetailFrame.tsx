import type { ComponentProps, ReactNode } from 'react';
import { ArrowLeft } from 'lucide-react';
import { Modal } from './ui';
import { DraftSurface } from './NavigationGuard';

export function DetailFrame({
  page = false,
  compact = false,
  headerStatus,
  ...props
}: ComponentProps<typeof Modal> & { page?: boolean; compact?: boolean; headerStatus?: ReactNode }) {
  if (!page) return <Modal {...props} />;
  return (
    <section
      className={`catalog-detail-page${compact ? ' catalog-detail-page-compact' : ''}`}
      aria-label={props.title}
    >
      <header className="catalog-detail-heading">
        <div>
          <h1>{props.title}</h1>
          <p>{props.description}</p>
        </div>
        <div className="catalog-detail-actions">
          {headerStatus}
          <button
            className={compact ? 'text-button catalog-detail-back' : 'button secondary'}
            onClick={props.onClose}
            disabled={props.busy}
            aria-label="Volver a la consulta"
          >
            <ArrowLeft size={16} /> {compact ? 'Volver' : 'Volver a la consulta'}
          </button>
        </div>
      </header>
      <DraftSurface>{props.children}</DraftSurface>
    </section>
  );
}
