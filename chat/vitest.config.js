import { defineConfig } from 'vitest/config'

// own config so vitest does not pick up the site's vite.config.js one folder up
export default defineConfig({ test: { include: ['test/**/*.test.js'] } })
