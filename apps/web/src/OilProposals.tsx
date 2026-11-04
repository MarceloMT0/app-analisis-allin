import { useQuery } from '@tanstack/react-query';
import { api } from './api';
import { Empty, ErrorBox, Modal } from './ui';
import type { CompatibilityPanel } from './technicalApi';

export function OilProposals({
  onClose,
  onCode,
}: {
  onClose: () => void;
  onCode: (code: string) => void;
}) {
  const result = useQuery({
    queryKey: ['compatibility-proposals'],
    queryFn: ({ signal }) =>
      api<{ items: CompatibilityPanel['proposals'] }>('/componentes/compatibilidades/propuestas', {
        signal,
      }),
    staleTime: 30000,
  });
  return (
    <Modal
      title="Propuestas de aceite"
      description="Códigos pendientes de revisión"
      open
      onClose={onClose}
    >
      {result.error && <ErrorBox error={result.error} retry={() => void result.refetch()} />}
      {!result.data && !result.error && <Empty title="Consultando propuestas…" />}
      {result.data && !result.data.items.length && <Empty title="Sin propuestas pendientes" />}
      {result.data?.items.map((item) => (
        <article key={item.code} className="cw-tile">
          <strong>{item.code}</strong>
          <p>{item.descriptions.join(' · ')}</p>
          <p className="cw-caption">{item.grade || 'Revisar viscosidad'}</p>
          <button
            className="text-button"
            onClick={() => {
              onClose();
              onCode(item.code);
            }}
          >
            Revisar código
          </button>
        </article>
      ))}
    </Modal>
  );
}
