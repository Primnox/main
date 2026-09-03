import React from 'react';
import { createRoot } from 'react-dom/client';
import { App } from './App';
import { captureInstallCallback } from './github/connect';
import { initTheme } from '@primnox/ui';
import './styles/tailwind.css';

// Before render, not in an effect — an effect runs after first paint, so a
// light-theme user would see the dark palette flash first.
initTheme();

// Before anything can construct the Supabase client: a GitHub App callback and
// a Supabase PKCE callback both arrive as `?code=`, and supabase-js consumes
// the first one it sees. This takes ours off the URL and leaves theirs alone.
captureInstallCallback();

const el = document.getElementById('root');
if (!el) throw new Error('#root missing');
createRoot(el).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
