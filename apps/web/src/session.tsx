import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';

export type Session = {
  enabled: boolean;
  username?: string;
  role: 'admin' | 'viewer';
  csrf_token?: string;
};
let currentSession: Session | undefined;
export function sessionHeaders(): Record<string, string> {
  return currentSession?.csrf_token ? { 'X-Allin-CSRF': currentSession.csrf_token } : {};
}
export function canWrite() {
  return !currentSession?.enabled || currentSession.role === 'admin';
}
async function auth(path: string, data?: object): Promise<Session> {
  const response = await fetch(`/auth/${path}`, {
    method: data ? 'POST' : 'GET',
    headers: { 'Content-Type': 'application/json', ...sessionHeaders() },
    body: data ? JSON.stringify(data) : undefined,
  });
  if (response.status === 401) throw new Error('Inicia sesión con tu cuenta.');
  if (!response.ok) throw new Error('No se pudo completar el acceso. Inténtalo más tarde.');
  const result = (await response.json()) as Session;
  if (path === 'me' && typeof result.enabled !== 'boolean')
    throw new Error('Respuesta de sesión inválida.');
  return result;
}

type SourceState = { source: string; status: string; last_success_day: string | null };
const sourceNames: Record<string, string> = {
  kilometraje: 'Kilometraje',
  salidas: 'Salidas',
  stock: 'Stock',
};
const sourceStates: Record<string, string> = {
  pending: 'Pendiente',
  source_pending: 'Fuente pendiente',
  verified: 'Captura verificada',
  queued: 'En espera',
  loading: 'Recalculando',
  loaded: 'Datos cargados',
  published: 'Publicado',
  stored: 'Almacenado',
  review_required: 'Necesita revisión',
};
type Ingestion = {
  id: string;
  source: string;
  status: string;
  target_day: string;
  error: string | null;
};
function Freshness({ admin }: { admin: boolean }) {
  const [open, setOpen] = useState(false);
  const [retryError, setRetryError] = useState('');
  const ingestions = useQuery<Ingestion[]>({
    queryKey: ['office-ingestions'],
    enabled: admin && open,
    queryFn: async ({ signal }) => {
      const response = await fetch('/system/ingestions', { signal });
      if (!response.ok) throw new Error('Seguimiento no disponible');
      return response.json() as Promise<Ingestion[]>;
    },
    refetchInterval: 60_000,
  });
  async function retry(id: string) {
    const response = await fetch(`/system/ingestions/${id}/retry`, {
      method: 'POST',
      headers: sessionHeaders(),
    });
    if (!response.ok) {
      const body = (await response.json()) as { detail?: string };
      setRetryError(body.detail ?? 'No se pudo reintentar.');
    } else {
      setRetryError('');
      await ingestions.refetch();
    }
  }
  const query = useQuery<SourceState[]>({
    queryKey: ['office-sources'],
    queryFn: async () => {
      const response = await fetch('/system/sources');
      if (!response.ok) throw new Error('Estado de fuentes no disponible');
      return response.json() as Promise<SourceState[]>;
    },
    refetchInterval: 60_000,
  });
  return (
    <details onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>Actualización de datos</summary>
      {query.isError ? (
        <p>Estado no disponible. Se conserva la última publicación.</p>
      ) : (
        query.data?.map((row) => (
          <p key={row.source}>
            {sourceNames[row.source]}: {row.last_success_day ?? 'sin verificación automática'} ·{' '}
            {sourceStates[row.status] ?? 'Estado por revisar'}
          </p>
        ))
      )}
      {admin && (
        <>
          <a href="/app/preventivos/importaciones">Revisar importaciones</a>
          {ingestions.data?.slice(0, 12).map((row) => (
            <p key={row.id}>
              {sourceNames[row.source]} · {row.target_day} ·{' '}
              {sourceStates[row.status] ?? 'Estado por revisar'}
              {row.error && <span> · {row.error}</span>}
              {row.status === 'review_required' && (
                <button onClick={() => void retry(row.id)}>Reintentar carga</button>
              )}
            </p>
          ))}
          <p role="alert">{retryError}</p>
        </>
      )}
    </details>
  );
}

export function SessionBoundary({ children }: { children: ReactNode }) {
  const client = useQueryClient();
  const [error, setError] = useState('');
  const [passwordForm, setPasswordForm] = useState(false);
  const query = useQuery({
    queryKey: ['session'],
    queryFn: () => auth('me'),
    retry: false,
    staleTime: 60_000,
    refetchInterval: 60_000,
  });
  currentSession = query.data;
  const sessionBar = useRef<HTMLElement>(null);
  useEffect(() => {
    const bar = sessionBar.current;
    if (!bar) return;
    const update = () =>
      document.documentElement.style.setProperty(
        '--office-session-height',
        `${bar.getBoundingClientRect().height}px`,
      );
    const observer = new ResizeObserver(update);
    observer.observe(bar);
    update();
    return () => {
      observer.disconnect();
      document.documentElement.style.removeProperty('--office-session-height');
    };
  }, [query.data?.enabled]);
  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setError('');
    try {
      const result = await auth('login', {
        username: form.get('username'),
        password: form.get('password'),
      });
      client.removeQueries({ predicate: (item) => item.queryKey[0] !== 'session' });
      currentSession = result;
      client.setQueryData(['session'], result);
    } catch (reason) {
      setError((reason as Error).message);
    }
  }
  async function logout() {
    await auth('logout', {});
    currentSession = undefined;
    client.clear();
    window.location.reload();
  }
  async function changePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    try {
      await auth('password', {
        current_password: data.get('current'),
        new_password: data.get('next'),
      });
      window.location.reload();
    } catch (reason) {
      setError((reason as Error).message);
    }
  }
  if (query.isPending) return <main className="office-login">Conectando con appAllin…</main>;
  if (!query.data || query.isError)
    return (
      <main className="office-login">
        <h1>appAllin</h1>
        <p>Accede con tu cuenta de oficina.</p>
        <form onSubmit={login}>
          <label>
            Usuario
            <input name="username" autoComplete="username" required maxLength={80} />
          </label>
          <label>
            Contraseña
            <input
              name="password"
              type="password"
              autoComplete="current-password"
              required
              maxLength={200}
            />
          </label>
          <button type="submit">Ingresar</button>
        </form>
        <p role="alert">{error || query.error?.message}</p>
      </main>
    );
  if (!query.data.enabled) return children;
  return (
    <>
      <aside ref={sessionBar} className="office-session" aria-label="Sesión de oficina">
        <span>
          {query.data.username} · {query.data.role === 'admin' ? 'Administrador' : 'Solo consulta'}
        </span>
        <Freshness admin={query.data.role === 'admin'} />
        <button onClick={() => setPasswordForm(!passwordForm)}>Contraseña</button>
        <button onClick={() => void logout()}>Cerrar sesión</button>
        {passwordForm && (
          <form onSubmit={changePassword}>
            <input
              aria-label="Contraseña actual"
              name="current"
              type="password"
              autoComplete="current-password"
              required
            />
            <input
              aria-label="Contraseña nueva"
              name="next"
              type="password"
              autoComplete="new-password"
              minLength={12}
              required
            />
            <button type="submit">Cambiar contraseña</button>
            <span role="alert">{error}</span>
          </form>
        )}
      </aside>
      {children}
    </>
  );
}
