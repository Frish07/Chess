import { build } from 'esbuild';
import { mkdir, readFile, readdir, writeFile } from 'node:fs/promises';
import { join } from 'node:path';

const here = import.meta.dirname;
const read = file => readFile(join(here, file), 'utf8');
const names = await readdir(join(here, 'pieces'));
const pieces = {};
for (const name of names.filter(name => /^[wb][PNBRQK]\.svg$/.test(name))) {
  pieces[name.slice(0, -4)] = 'data:image/svg+xml;base64,' + (await readFile(join(here, 'pieces', name))).toString('base64');
}
if (Object.keys(pieces).length !== 12) throw new Error('Chess piece set is incomplete');

const result = await build({
  absWorkingDir: here,
  entryPoints: ['app.js'],
  bundle: true,
  write: false,
  format: 'iife',
  target: ['es2022'],
  minify: true,
  legalComments: 'inline',
  plugins: [{
    name: 'inline-pieces',
    setup(bundle) {
      bundle.onResolve({ filter: /^frishfish:pieces$/ }, () => ({ path: 'pieces', namespace: 'inline' }));
      bundle.onLoad({ filter: /.*/, namespace: 'inline' },
        () => ({ contents: `export default ${JSON.stringify(pieces)};`, loader: 'js' }));
    },
  }],
});

const directory = process.env.FRISHFISH_WEB_ENGINE || join(here, '.engine');
const escape = text => text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const license = await read('../frishfish/licenses/Copying.txt');
const chessLicense = await read('node_modules/chess.js/LICENSE');
const credits =
  '<p>FrishFish Web · лицензия GPLv3. Движок FrishFish 19 Lite основан на Stockfish и браузерном порте Nathan Rugg / Stockfish.js. Сеть Lite предоставил sscg13.</p>' +
  '<p>Фигуры Colin M. L. Burnett · GPLv2+. Правила партии через chess.js · BSD 2-Clause.</p>' +
  '<p><a href="https://github.com/Frish07/Chess/releases/latest">Релиз и соответствующие исходники</a></p>' +
  `<details><summary>Тексты лицензий</summary><pre>${escape(chessLicense + '\n' + license)}</pre></details>`;
const replacements = {
  APP_CSS: await read('style.css'),
  APP_JS: result.outputFiles[0].text.replace(/<\/script/gi, '<\\/script'),
  ENGINE_JS: (await readFile(join(directory, 'frishfish-web.js'))).toString('base64'),
  ENGINE_WASM: (await readFile(join(directory, 'frishfish-web.wasm'))).toString('base64'),
  CREDITS: credits,
};
const html = (await read('index.html')).replace(/\/\* (APP_CSS|APP_JS|ENGINE_JS|ENGINE_WASM|CREDITS) \*\//g,
  (_, name) => replacements[name]);
await mkdir(join(here, 'dist'), { recursive: true });
await writeFile(join(here, 'dist', 'FrishFish.html'), html);
console.log(`FrishFish.html · ${(Buffer.byteLength(html) / (1024 * 1024)).toFixed(2)} MiB`);
