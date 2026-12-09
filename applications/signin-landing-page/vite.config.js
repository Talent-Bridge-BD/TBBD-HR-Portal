import { defineConfig } from 'vite'
import { resolve } from 'node:path'

function employerAccessRoute() {
  const installRoute = (server) => {
    server.middlewares.use((req, res, next) => {
      const url = new URL(req.url || '/', 'http://localhost')

      if (url.pathname === '/employer-access-request') {
        req.url = `/employer-access-request.html${url.search}`
      }

      next()
    })
  }

  return {
    name: 'tbbd-employer-access-route',
    configureServer: installRoute,
    configurePreviewServer: installRoute
  }
}

export default defineConfig({
  esbuild: {
    jsx: 'automatic'
  },

  plugins: [employerAccessRoute()],

  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true
      }
    }
  },

  preview: {
    host: '127.0.0.1',
    port: 4173,
    strictPort: true
  },

  build: {
    rollupOptions: {
      input: {
        main: resolve(process.cwd(), 'index.html'),
        redirect: resolve(process.cwd(), 'redirect.html')
      }
    }
  }
})
