import { defineConfig, searchForWorkspaceRoot } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath } from 'node:url'
export default defineConfig({
  plugins: [vue()],
  server: { host: '127.0.0.1', fs: { allow: [searchForWorkspaceRoot(process.cwd()), fileURLToPath(new URL('../..', import.meta.url))] } },
})
