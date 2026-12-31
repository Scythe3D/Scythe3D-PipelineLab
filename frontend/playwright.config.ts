import process from 'node:process';
import { defineConfig, devices } from '@playwright/test';

const isCI = !!process.env.CI;

export default defineConfig({
  testDir: './tests',
  timeout: 30_000,
  expect: { timeout: 5_000 },
  fullyParallel: true,
  workers: 1,
  reporter: 'list',
  use: {
    baseURL: 'http://127.0.0.1:5175',
    channel: isCI ? undefined : 'msedge',
    trace: 'retain-on-failure',
  },
  projects: [{ name: 'edge', use: { ...devices['Desktop Chrome'] } }],
  webServer: [
    {
      command: isCI
        ? 'cd ../backend && PIPELINELAB_DATABASE_URL=sqlite:///./data/e2e/pipelinelab.db PIPELINELAB_DATA_DIRECTORY=./data/e2e PIPELINELAB_BACKEND_PORT=8001 PIPELINELAB_CORS_ORIGINS=http://127.0.0.1:5175,http://localhost:5175 PIPELINELAB_MAX_UPLOAD_SIZE_BYTES=1048576 PIPELINELAB_MAX_DATASET_ROWS=1000 PIPELINELAB_MAX_DATASET_COLUMNS=100 PIPELINELAB_MAX_PREVIEW_ROWS=50 python -m uvicorn app.main:app --host 127.0.0.1 --port 8001'
        : 'cmd /c ..\\scripts\\e2e-backend.bat',
      url: 'http://127.0.0.1:8001/api/health',
      reuseExistingServer: !process.env.CI,
      timeout: 60_000,
    },
    {
      command: isCI
        ? 'VITE_PROXY_TARGET=http://127.0.0.1:8001 npm run dev -- --host 127.0.0.1 --port 5175'
        : 'cmd /c ..\\scripts\\e2e-frontend.bat',
      url: 'http://127.0.0.1:5175',
      reuseExistingServer: !process.env.CI,
      timeout: 60_000,
    },
  ],
});
