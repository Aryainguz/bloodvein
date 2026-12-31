import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  base: '/chvein/',
  plugins: [react()],
  build: {
    outDir: 'dist',
    sourcemap: false,
  },
});
