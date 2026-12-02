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
  if (response.status === 401)
    throw new Error(
      path === 'login'
        ? 'Usuario o contraseña incorrectos. Revisa tus datos e inténtalo de nuevo.'
        : 'Inicia sesión con tu cuenta.',
    );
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
function useOfficeSources() {
  return useQuery<SourceState[]>({
    queryKey: ['office-sources'],
    queryFn: async () => {
      const response = await fetch('/system/sources');
      if (!response.ok) throw new Error('Estado de fuentes no disponible');
      return response.json() as Promise<SourceState[]>;
    },
    refetchInterval: 60_000,
  });
}

function SourceDates() {
  const query = useOfficeSources();
  if (query.isError) return <p>Estado no disponible. Se conserva la última publicación.</p>;
  return query.data?.map((row) => (
    <p key={row.source}>
      {sourceNames[row.source]}: {row.last_success_day ?? 'sin verificación automática'} ·{' '}
      {sourceStates[row.status] ?? 'Estado por revisar'}
    </p>
  ));
}

function useOfficeIngestions(open: boolean) {
  return useQuery<Ingestion[]>({
    queryKey: ['office-ingestions'],
    enabled: open,
    queryFn: async ({ signal }) => {
      const response = await fetch('/system/ingestions', { signal });
      if (!response.ok) throw new Error('Seguimiento no disponible');
      return response.json() as Promise<Ingestion[]>;
    },
    refetchInterval: 60_000,
  });
}

async function ingestionRetryError(id: string) {
  try {
    const response = await fetch(`/system/ingestions/${id}/retry`, {
      method: 'POST',
      headers: sessionHeaders(),
    });
    if (response.ok) return '';
    const body: { detail?: unknown } | null = await response.json().catch(() => null);
    const detail = body?.detail;
    return typeof detail === 'string' && detail.trim() ? detail : 'No se pudo reintentar.';
  } catch {
    return 'No se pudo confirmar el reintento. Revisa la ejecución antes de intentarlo otra vez.';
  }
}

function useIngestionRetry(refetch: () => Promise<unknown>) {
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const pending = useRef(false);
  async function retry(id: string) {
    if (pending.current) return;
    pending.current = true;
    setBusy(true);
    try {
      const failure = await ingestionRetryError(id);
      setError(failure);
      if (!failure) await refetch();
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }
  return { error, busy, retry };
}

function IngestionRow({
  row,
  onRetry,
  busy,
}: {
  row: Ingestion;
  onRetry: (id: string) => Promise<void>;
  busy: boolean;
}) {
  return (
    <p>
      {sourceNames[row.source]} · {row.target_day} ·{' '}
      {sourceStates[row.status] ?? 'Estado por revisar'}
      {row.error && <span> · {row.error}</span>}
      {row.status === 'review_required' && (
        <button disabled={busy} onClick={() => void onRetry(row.id)}>
          Reintentar carga
        </button>
      )}
    </p>
  );
}

function OfficeIngestions({ open }: { open: boolean }) {
  const ingestions = useOfficeIngestions(open);
  const { error, busy, retry } = useIngestionRetry(ingestions.refetch);
  return (
    <>
      <a href="/app/preventivos/importaciones">Revisar importaciones</a>
      {ingestions.data?.slice(0, 12).map((row) => (
        <IngestionRow key={row.id} row={row} onRetry={retry} busy={busy} />
      ))}
      <p role="alert">{error}</p>
    </>
  );
}

function Freshness({ admin }: { admin: boolean }) {
  const [open, setOpen] = useState(false);
  return (
    <details onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>Actualización de datos</summary>
      <SourceDates />
      {admin && <OfficeIngestions open={open} />}
    </details>
  );
}

function useOfficeSession() {
  const query = useQuery({
    queryKey: ['session'],
    queryFn: () => auth('me'),
    retry: false,
    staleTime: 60_000,
    refetchInterval: 60_000,
  });
  currentSession = query.data;
  return query;
}

function useSessionHeight(enabled: boolean) {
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
  }, [enabled]);
  return sessionBar;
}

function useSessionActions() {
  const client = useQueryClient();
  const [error, setError] = useState('');
  const [signingIn, setSigningIn] = useState(false);
  const loginPending = useRef(false);

  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (loginPending.current) return;
    const form = new FormData(event.currentTarget);
    loginPending.current = true;
    setSigningIn(true);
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
    } finally {
      loginPending.current = false;
      setSigningIn(false);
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
  return { error, signingIn, login, logout, changePassword };
}

function LoginPrompt({
  login,
  error,
  busy,
}: {
  login: (event: FormEvent<HTMLFormElement>) => Promise<void>;
  error?: string;
  busy: boolean;
}) {
  return (
    <main className="office-login">
      <h1>appAllin</h1>
      <p>Accede con tu cuenta de oficina.</p>
      <form onSubmit={login} aria-busy={busy}>
        <label>
          Usuario
          <input
            name="username"
            placeholder="administrador"
            autoComplete="username"
            required
            maxLength={80}
          />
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
        <button type="submit" disabled={busy}>
          {busy ? 'Iniciando sesión…' : 'Iniciar sesión'}
        </button>
      </form>
      <p role="alert">{error}</p>
    </main>
  );
}

function ChangePasswordForm({
  changePassword,
  error,
}: Pick<ReturnType<typeof useSessionActions>, 'changePassword' | 'error'>) {
  return (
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
  );
}

function SessionBar({
  session,
  actions,
  bar,
}: {
  session: Session;
  actions: ReturnType<typeof useSessionActions>;
  bar: ReturnType<typeof useSessionHeight>;
}) {
  const [passwordForm, setPasswordForm] = useState(false);
  const admin = session.role === 'admin';
  return (
    <aside ref={bar} className="office-session" aria-label="Sesión de oficina">
      <span>
        {session.username} · {admin ? 'Administrador' : 'Solo consulta'}
      </span>
      <Freshness admin={admin} />
      <button onClick={() => setPasswordForm((visible) => !visible)}>Contraseña</button>
      <button onClick={() => void actions.logout()}>Cerrar sesión</button>
      {passwordForm && (
        <ChangePasswordForm changePassword={actions.changePassword} error={actions.error} />
      )}
    </aside>
  );
}

export function SessionBoundary({ children }: { children: ReactNode }) {
  const query = useOfficeSession();
  const actions = useSessionActions();
  const bar = useSessionHeight(Boolean(query.data?.enabled));
  if (query.isPending) return <main className="office-login">Conectando con appAllin…</main>;
  if (query.isError)
    return (
      <LoginPrompt
        login={actions.login}
        busy={actions.signingIn}
        error={
          actions.error ||
          (query.error.message === 'Inicia sesión con tu cuenta.' ? undefined : query.error.message)
        }
      />
    );
  if (!query.data.enabled) return children;
  return (
    <>
      <SessionBar session={query.data} actions={actions} bar={bar} />
      {children}
    </>
  );
}
