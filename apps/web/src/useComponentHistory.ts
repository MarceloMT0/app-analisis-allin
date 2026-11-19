import { useInfiniteQuery } from '@tanstack/react-query';
import { api, type ComponentHistory } from './api';

const pageSize = 50;
export function useComponentHistory(enabled: boolean) {
  const result = useInfiniteQuery({
    queryKey: ['components-history'],
    initialPageParam: 0,
    queryFn: ({ signal, pageParam }) =>
      api<ComponentHistory[]>(`/componentes/historial?offset=${pageParam}&limit=${pageSize + 1}`, {
        signal,
      }),
    getNextPageParam: (lastPage, _pages, offset) =>
      lastPage.length > pageSize ? offset + pageSize : undefined,
    enabled,
  });
  return {
    ...result,
    entries: result.data?.pages.flatMap((entries) => entries.slice(0, pageSize)),
  };
}
