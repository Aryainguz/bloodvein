import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { buildDocs } from './docs.mjs';

export default defineConfig({
  base: '/chvein/',
  plugins: [react()],
  build: { rollupOptions: { input: buildDocs() } },
});
