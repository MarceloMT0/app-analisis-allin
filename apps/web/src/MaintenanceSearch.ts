import { useEffect, useState } from 'react';

export function useMaintenanceSearch(query: string) {
  const [search, setSearch] = useState(query);
  useEffect(() => {
    const timer = setTimeout(() => setSearch(query), 250);
    return () => clearTimeout(timer);
  }, [query]);
  return [search, setSearch] as const;
}
