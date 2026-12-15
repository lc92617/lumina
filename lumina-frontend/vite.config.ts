import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { resolve } from 'path'
import http from 'node:http'

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': resolve(__dirname, 'src')
    }
  },
  server: {
    port: 3000,
    host: true,
    proxy: {
      // React 保留原 Vite base，仅代理独立入口、开发模块和热更新连接。
      '^/wealth-advisor-react/?(?:[?]|$)': {
        target: 'http://localhost:5173',
        rewrite: path => path.replace(/^\/wealth-advisor-react\/?/, '/wealth-advisor/')
      },
      '^/wealth-advisor/(?:@|src/|node_modules/|assets/|favicon[.]svg|[?]token=)': {
        target: 'http://localhost:5173',
        ws: true
      },

      // 两个版本的业务接口都走 Gateway
      // Node http-proxy 与 Reactor Netty 默认有 "Data after Connection: close" 兼容问题，
      // 通过强制 keep-alive 请求头 + keep-alive agent 解决
      '/wealth-advisor/api': { target: 'http://localhost:8080' },

      '/api': {
        target: 'http://localhost:8080',
        changeOrigin: true,
        agent: new http.Agent({ keepAlive: true, maxSockets: 64 }),
        configure: (proxy) => {
          proxy.on('proxyReq', (proxyReq) => {
            proxyReq.setHeader('Connection', 'keep-alive')
          })
        }
      }
    }
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
    chunkSizeWarningLimit: 1500,
    rollupOptions: {
      output: {
        manualChunks: {
          'vue-vendor': ['vue', 'vue-router', 'pinia'],
          'element-plus': ['element-plus', '@element-plus/icons-vue']
        }
      }
    }
  }
})
