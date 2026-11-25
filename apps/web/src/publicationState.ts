import { useEffect, useRef, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { appApi } from './api';
import { affectedPublicationQueries, type PublicationState } from './publicationDependencies';

/** Only the application observer polls; consumers share its cached result. */
export function usePublicationState(poll = false) {
  const [visible, setVisible] = useState(!document.hidden);
  useEffect(() => {
    if (!poll) return;
    const changed = () => setVisible(!document.hidden);
    document.addEventListener('visibilitychange', changed);
    return () => document.removeEventListener('visibilitychange', changed);
  }, [poll]);
  return useQuery({
    queryKey: ['publication-state'],
    queryFn: ({ signal }) =>
      appApi<PublicationState>('/preventivos/publicaciones/estado', { signal }),
    enabled: !poll || visible,
    retry: false,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    refetchInterval: poll && visible ? (query) => (query.state.data?.active ? 3000 : 30000) : false,
  });
}

export function usePublicationObserver() {
  const client = useQueryClient();
  const status = usePublicationState(true);
  const previous = useRef<PublicationState | undefined>(undefined);
  useEffect(() => {
    const operation = () => void client.invalidateQueries({ queryKey: ['publication-state'] });
    window.addEventListener('allin:operation', operation);
    return () => window.removeEventListener('allin:operation', operation);
  }, [client]);
  useEffect(() => {
    const next = status.data,
      before = previous.current;
    if (!next) return;
    previous.current = next;
    if (!before) return;
    affectedPublicationQueries(before, next).forEach(
      (key) => void client.invalidateQueries({ queryKey: [key] }),
    );
  }, [client, status.data]);
  return status;
}
