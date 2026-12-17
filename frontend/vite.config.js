import { defineConfig, loadEnv } from 'vite'
import { resolve } from 'path'
import react from '@vitejs/plugin-react'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')

  return {
    resolve: {
      alias: {
        'react/jsx-runtime': resolve(import.meta.dirname, 'node_modules/react/jsx-runtime.js'),
        'react/jsx-dev-runtime': resolve(import.meta.dirname, 'node_modules/react/jsx-dev-runtime.js'),
      },
    },
    plugins: [react()],

    build: {
      rolldownOptions: {
        output: {
          codeSplitting: {
            groups: [
              {
                name: 'react-vendor',
                test: /node_modules[\\/](react|react-dom|scheduler)[\\/]/,
                priority: 20,
              },
              {
                name: 'msal-vendor',
                test: /node_modules[\\/]@azure[\\/]msal-browser[\\/]/,
                priority: 15,
              },
              {
                name: 'vendor',
                test: /node_modules[\\/]/,
                priority: 10,
              },
            ],
          },
        },
        input: {
          main: resolve(import.meta.dirname, 'index.html'),
          redirect: resolve(import.meta.dirname, 'redirect.html'),
          employer_access_request: resolve(import.meta.dirname, 'employer-access-request.html'),
        },
      },
    },

    server: {
      proxy: {
        '/mcp': {
          target:
            'https://tbbd-hr-copilot.loyaltrademanagement.com',
          changeOrigin: true,
          secure: true,
        },

        '/api': {
          target: 'http://127.0.0.1:8000',
          changeOrigin: true,
        },
      },
    },
  }
})
