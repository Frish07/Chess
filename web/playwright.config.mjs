import { defineConfig, devices } from '@playwright/test';

const executablePath = process.env.CHROMIUM_PATH;
const chrome = executablePath ? { launchOptions: { executablePath } } : {};
export default defineConfig({
  testDir: './tests',
  timeout: 50000,
  workers: 2,
  use: { headless: true },
  projects: [
    { name: 'desktop', use: { ...devices['Desktop Chrome'], ...chrome } },
    { name: 'android', use: { ...devices['Pixel 7'], ...chrome } },
    ...(process.env.TEST_WEBKIT ? [{ name: 'ios-webkit', use: { ...devices['iPhone 13'] } }] : []),
  ],
});
