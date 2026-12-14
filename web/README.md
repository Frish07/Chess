# FrishFish Web

Адаптивная игра против FrishFish с четырьмя уровнями сложности, выбором белых, чёрных или случайной стороны, переворотом доски, историей и экспортом PGN. Поддерживаются все семь режимов движка. [Готовая сборка](https://github.com/Frish07/Chess/releases/latest)

Скачайте `FrishFish.html` и откройте его в современном браузере с WebAssembly SIMD. Файл содержит интерфейс, фигуры и однопоточный FrishFish 19 Lite в WebAssembly. Браузер запускает движок в Worker. Локальный файл работает без сети. На мобильном просмотрщик документов может блокировать выполнение HTML. Для таких устройств можно открыть размещённую копию страницы в браузере.

## Сборка

Нужны Node.js 24, Python 3.12, Git, Make и активированный Emscripten 6.0.9. Эти инструменты нужны разработчику и GitHub Actions для сборки. Готовому приложению достаточно браузера.

~~~bash
cd web
npm ci
python build-engine.py
npm run build
npx playwright install chromium webkit
TEST_WEBKIT=1 npm test
~~~

`dist/FrishFish.html` содержит всё необходимое для игры. `.engine/FrishFish-Web-source.tar.gz` содержит соответствующие исходники. GitHub Actions при теге `web-vX.Y.Z` собирает и тестирует оба файла, затем публикует их с SHA-256. При включённых GitHub Pages с источником **GitHub Actions** тот же HTML доступен как `index.html`. [Workflow](../.github/workflows/web-release.yml)

## Движок и лицензии

Браузерный порт закреплён на Stockfish.js `v19.0.2`, коммит `6ab3d63f7fe06d609b113f1caff2eac039542843`. Сборка автоматически объединяет его с C++ изменениями FrishFish. Для компактности используется Lite NNUE `nn-61e7af4bb97d.nnue` с проверкой полного SHA-256. По силе игры веб-сборка отличается от нативной сборки с полноразмерной NNUE. [Stockfish.js и авторы](https://github.com/nmrugg/stockfish.js/tree/6ab3d63f7fe06d609b113f1caff2eac039542843)

Интерфейс и браузерный движок распространяются под GPLv3. Фигуры Cburnett создал Colin M. L. Burnett. Они взяты из Lichess и распространяются под GPLv2+. Логика правил chess.js 1.4.0 распространяется под BSD 2-Clause. Лицензии доступны внутри приложения. [GPLv3](../frishfish/licenses/Copying.txt) · [Источник фигур](https://github.com/lichess-org/lila/tree/5b44d719ec5913dd62aa965f4b8d21e60a00c2c1/public/piece/cburnett)
