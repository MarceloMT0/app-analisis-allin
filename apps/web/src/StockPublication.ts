import { useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { appApi } from './api';
import { useViewActive } from './navigation';
import type { StockOptions } from './stockData';
import { updateStock } from './StockQuery';

const optionsKey = (calculation: string | null) => ['stock-options', calculation];

function requestOptions(calculation: string | null = null, signal?: AbortSignal) {
  const query = calculation ? '?' + new URLSearchParams({ calculation_id: calculation }) : '';
  return appApi<StockOptions>('/stock/opciones' + query, { signal });
}

export function useStockOptions(pinned: string | null) {
  const client = useQueryClient();
  const options = useQuery({
    queryKey: optionsKey(pinned),
    queryFn: ({ signal }) => requestOptions(pinned, signal),
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    retry: false,
  });
  const { data, dataUpdatedAt } = options;
  useEffect(() => {
    if (!pinned && data?.calculation_id) {
      client.setQueryData(optionsKey(data.calculation_id), data, { updatedAt: dataUpdatedAt });
      updateStock({ stockCalculation: data.calculation_id }, false, true);
    }
  }, [pinned, data, dataUpdatedAt, client]);
  return options;
}

function useLatestStock(identity: string) {
  const [newVersion, setNewVersion] = useState<string | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    const check = async () => {
      const value = await requestOptions(null, controller.signal).catch(() => null);
      if (value && !controller.signal.aborted) setNewVersion(value.latest_calculation_id);
    };
    const timer = setInterval(() => void check(), 30000);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, [identity]);
  return { newVersion, setNewVersion };
}

export function useStockRefresh(identity: string) {
  const active = useViewActive();
  const client = useQueryClient();
  const { newVersion, setNewVersion } = useLatestStock(identity);
  const [refreshing, setRefreshing] = useState(false);
  const [refreshError, setRefreshError] = useState<Error | null>(null);

  async function refresh() {
    setRefreshing(true);
    setRefreshError(null);
    try {
      const result = await requestOptions();
      if (!active.current) return;
      client.setQueryData(optionsKey(null), result);
      if (result.calculation_id) {
        client.setQueryData(optionsKey(result.calculation_id), result);
        updateStock({ stockCalculation: result.calculation_id }, true);
      }
      setNewVersion(null);
    } catch (error) {
      setRefreshError(error as Error);
    } finally {
      setRefreshing(false);
    }
  }

  return {
    refreshing,
    refreshError,
    refresh,
    hasUpdate: Boolean(newVersion && newVersion !== identity),
  };
}
