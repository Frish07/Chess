import { expect, test } from '@playwright/test';

const artifact = new URL('../dist/FrishFish.html', import.meta.url);
const appURL = process.env.TEST_OVER_HTTP ? 'http://127.0.0.1:41731/' : artifact.href;
const square = (page, name) => page.locator(`[data-square="${name}"]`);
const yourTurn = page => expect(page.locator('#status-text')).toHaveText('Ваш ход', { timeout: 30000 });

test.beforeEach(async ({ page }) => {
  await page.route(/^https?:/, route => route.request().url() === appURL
    ? route.fulfill({ path: artifact.pathname, contentType: 'text/html; charset=utf-8' })
    : route.abort());
  await page.goto(appURL);
  await yourTurn(page);
});

test('plays offline with the bundled FrishFish and flips during the game', async ({ page }) => {
  const consoleErrors = [];
  page.on('pageerror', error => consoleErrors.push(error.message));
  await expect(page.locator('#board button')).toHaveCount(64);
  await expect(page.locator('#board button').first()).toHaveAttribute('data-square', 'a8');
  await square(page, 'e2').click();
  await expect(square(page, 'e4')).toHaveClass(/legal/);
  await square(page, 'e5').click();
  await expect(square(page, 'e2')).toHaveAccessibleName(/Пешка/);
  await square(page, 'e2').click();
  await square(page, 'e4').click();
  await yourTurn(page);
  await expect(page.locator('#move-list .move-row span').nth(1)).toHaveText('e4');
  await expect(page.locator('#move-list .move-row span').nth(2)).not.toBeEmpty();
  await page.getByRole('button', { name: 'Перевернуть доску' }).click();
  await expect(page.locator('#board button').first()).toHaveAttribute('data-square', 'h1');
  await expect(page.locator('#top-player')).toContainText('Вы');
  await expect(square(page, 'e4')).toHaveAccessibleName(/Пешка/);
  await expect(page.locator('#move-list')).toContainText('e4');
  await page.getByRole('button', { name: 'Отменить ход' }).click();
  await yourTurn(page);
  await expect(square(page, 'e2')).toHaveAccessibleName(/Пешка/);
  expect(consoleErrors).toEqual([]);
});

test('applies difficulty, mode and side, and plays the first move as White', async ({ page }, testInfo) => {
  const commands = [];
  await page.exposeFunction('recordCommand', text => commands.push(text));
  await page.evaluate(() => {
    const send = Worker.prototype.postMessage;
    Worker.prototype.postMessage = function (message, ...args) {
      window.recordCommand(message);
      return send.call(this, message, ...args);
    };
  });

  await page.locator('label').filter({ hasText: /^Новичок$/ }).click();
  await page.locator('label').filter({ hasText: /^Чёрные$/ }).click();
  await page.locator('summary').filter({ hasText: 'Режим движка' }).click();
  await page.locator('#mode').selectOption('Tactical');
  await page.getByRole('button', { name: /Новая партия/ }).click();
  await yourTurn(page);
  await expect(page.locator('#board button').first()).toHaveAttribute('data-square', 'h1');
  await expect(page.locator('#bottom-player')).toContainText('Вы');
  await expect(page.locator('#top-player')).toContainText('Новичок');
  await expect(page.locator('#move-list .move-row span').nth(1)).not.toBeEmpty();
  expect(commands).toContain('setoption name FrishFish Mode value Tactical');
  expect(commands).toContain('setoption name Skill Level value 0');
  expect(commands).toContain('go nodes 1800');

  const board = await page.locator('#board').boundingBox();
  expect(Math.abs(board.width - board.height)).toBeLessThan(2);
  const viewport = page.viewportSize();
  expect(await page.locator('body').evaluate(body => body.scrollWidth)).toBeLessThanOrEqual(viewport.width);
  if (process.env.WEB_SCREENSHOTS) await page.screenshot({ path: `${process.env.WEB_SCREENSHOTS}/${testInfo.project.name}.png`, fullPage: true });
});

test('browser binary exposes FrishFish modes and its C++ proof search', async ({ page }) => {
  const proof = await page.evaluate(() => {
    const blob = (id, type) => new Blob([
      Uint8Array.from(atob(document.getElementById(id).textContent.trim()), c => c.charCodeAt(0)),
    ], { type });
    const wasm = URL.createObjectURL(blob('engine-wasm', 'application/wasm'));
    const script = URL.createObjectURL(blob('engine-js', 'text/javascript'));
    return new Promise((resolve, reject) => {
      const probe = new Worker(`${script}#${encodeURIComponent(wasm)}`);
      const messages = [];
      const finish = (error) => {
        clearTimeout(timeout);
        probe.terminate();
        URL.revokeObjectURL(script);
        URL.revokeObjectURL(wasm);
        error ? reject(new Error(error)) : resolve(messages);
      };
      const timeout = setTimeout(() => finish('UCI probe timeout'), 20000);
      probe.onerror = error => finish(error.message);
      probe.onmessage = ({ data }) => {
        messages.push(data);
        if (data === 'uciok') {
          probe.postMessage('setoption name FrishFish Mode value Tactical');
          probe.postMessage('position startpos moves e2e4 e7e5 g1f3 b8c6 f1c4 d7d6 b1c3 c8g4 h2h3 g4h5 f3e5 h5d1');
          probe.postMessage('go depth 5');
        } else if (data.startsWith('bestmove')) finish();
      };
      probe.postMessage('uci');
    });
  });
  expect(proof.some(line => line.startsWith('id name FrishFish'))).toBeTruthy();
  expect(proof.some(line => line.includes('option name FrishFish Mode') && line.includes('Ultimate'))).toBeTruthy();
  expect(proof.some(line => line.includes('FrishFish mate proof plies 3'))).toBeTruthy();
  expect(proof.at(-1)).toMatch(/^bestmove c4f7/);
});
