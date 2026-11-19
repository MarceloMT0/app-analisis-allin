import { ArrowLeft } from 'lucide-react';
import { useLocation } from './navigation';

export function StockReturn() {
  const location = useLocation(),
    url = new URL(location, window.location.origin);
  const value = url.searchParams.get('stockReturn');
  if (url.pathname === '/app/datos/stock' || !value || !/^\/app\/datos\/stock(?:\?|$)/.test(value))
    return null;
  const target = new URL(value, window.location.origin);
  if (target.origin !== window.location.origin || target.pathname !== '/app/datos/stock')
    return null;
  return (
    <a className="context-back" href={value}>
      <ArrowLeft size={16} /> Volver a Stock y cobertura
    </a>
  );
}
