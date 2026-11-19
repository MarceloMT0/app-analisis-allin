import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { App } from './App';
import { SessionBoundary } from './session';
import './styles/office.css';
import './styles.css';
import './styles/modern.css';
import './module-home.css';
import './vehicle-modules.css';
import './styles/workspaces.css';
import './styles/auto-sidebar.css';
import './styles/reorganization.css';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, staleTime: 10_000 },
    mutations: { retry: false },
  },
});

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <SessionBoundary>
        <App />
      </SessionBoundary>
    </QueryClientProvider>
  </StrictMode>,
);
