# FrishFish

FrishFish — исследовательская модификация Stockfish на C++. Цель проекта — улучшить качество решений при сопоставимом вычислительном бюджете. Первая гипотеза проверяет повторный поиск в корне после fail-high. [План исследований](../ROADMAP.md) описывает последующие этапы.

## Исходная версия и лицензия

Базовая версия — официальный Stockfish 19, тег `sf_19`, коммит `edb0d9db6731067ec50ce619ff372b463bc4dd5d`. [Релиз](https://github.com/official-stockfish/Stockfish/releases/tag/sf_19) · [Исходники](https://github.com/official-stockfish/Stockfish/tree/edb0d9db6731067ec50ce619ff372b463bc4dd5d)

[Манифест](upstream.json) фиксирует коммит и полный SHA-256 NNUE. Сборка Classic проверяет тег и загружает исходный код без изменений. Сборка FrishFish применяет [патч C++](patches/0001-verify-fail-high.patch) к тому же дереву. Оба бинарника встраивают один и тот же оригинальный NNUE. Сборщик сохраняет SHA-256 бинарника, сети и применённых патчей.

Исходный C++ FrishFish распространяется под GPLv3. Для получения соответствующего исходного кода нужны закреплённое дерево Stockfish, патчи и сценарий сборки из этой директории. При распространении бинарников предоставляйте получателям соответствующие исходники, включая сеть, инструкции сборки и уведомления. [GPLv3](licenses/Copying.txt) · [Авторы Stockfish](licenses/AUTHORS)

## Сборка и UCI

Linux x64 требует Git, GNU Make, GCC с поддержкой C++17 и Python 3.10+. На Windows x64 используйте терминал MSYS2 UCRT64 и установите зависимости.

~~~bash
pacman -S --needed git make curl mingw-w64-ucrt-x86_64-gcc mingw-w64-ucrt-x86_64-python mingw-w64-ucrt-x86_64-python-pip
~~~

В корне Chess выполните команды ниже. На Windows добавьте `--cxx g++` к вызовам сборки. Выберите `--arch x86-64-avx2` для обеих сборок на совместимом процессоре.

~~~bash
python -m venv .venv
# Linux
source .venv/bin/activate
# Windows MSYS2 UCRT64: source .venv/Scripts/activate
python -m pip install -r requirements.txt
python frishfish/build.py classic
python frishfish/build.py enhanced
python frishfish/smoke.py frishfish/.build/classic frishfish/.build/enhanced
~~~

На Windows имена бинарников оканчиваются на `.exe`. [Сборки и тест UCI в GitHub Actions](../.github/workflows/frishfish.yml)

В интерфейсе UCI используйте бинарник `classic` для Classic. Для Enhanced запустите `enhanced` и включите опцию.

~~~text
uci
setoption name FrishFish Verify Fail High value true
isready
position startpos
go nodes 50000
~~~

На глубине от 8 полуходов Enhanced сохраняет глубину итерации с поправкой менеджера времени на первых двух повторных поисках после fail-high. В исходном алгоритме каждый fail-high дополнительно уменьшает глубину повторного поиска. Гипотеза состоит в том, что более глубокая перепроверка верхнего выхода из окна аспирации даст более точный главный вариант. Она также расходует часть бюджета, доступного для следующей итерации. Опция выключена по умолчанию для контрольных прогонов.

## Сравнение

Команды ниже запускаются из `frishfish/`. Сначала выполните Classic против Classic. Затем меняйте один фактор на прогон. `--verify` включает патч, а его отсутствие в матче с `enhanced` даёт абляцию. Параметр `--candidate-multiplier` увеличивает бюджет только второго движка. Замер при `--unit ms` чувствителен к нагрузке машины. Для замера времени запускайте один турнир на машине и сохраняйте параметры оборудования. На Windows добавьте `.exe` к путям движков.

~~~bash
python compare.py .build/classic .build/classic --pairs 4 --budget 4000 --out runs/baseline
python compare.py .build/classic .build/enhanced --pairs 4 --budget 4000 --out runs/ablation-off
python compare.py .build/classic .build/enhanced --verify --pairs 4 --budget 4000 --out runs/equal
python compare.py .build/classic .build/enhanced --verify --pairs 4 --budget 4000 --candidate-multiplier 2 --out runs/double
python compare.py .build/classic .build/enhanced --verify --pairs 4 --unit ms --budget 20 --out runs/equal-time

python suite.py .build/classic .build/classic --out runs/suite-classic.json
python suite.py .build/enhanced .build/classic --verify --out runs/suite-enhanced.json
~~~

Турнир чередует цвета на одинаковых дебютах, использует один поток и одинаковый Hash. Он сохраняет PGN, идентификаторы сборок, число узлов и доли побед, ничьих и поражений. Для завершённых выборок он рассчитывает логистический Elo и консервативный 95% интервал Хёффдинга по средним очкам дебютных пар. Границы интервала предполагают независимость пар. При малой и специально отобранной книге результаты описывают только данный прогон. `null` в интервале Elo означает неограниченную границу. При незавершённых партиях отчёт фиксирует их отдельно и пропускает Elo.

Набор позиций фиксирует совпадение с тактическими ответами, длину мата и качество защиты. На стратегических позициях отчёт показывает согласие с эталоном в пределах 30 сантипешек. Эталон — Classic с большим бюджетом, включая проверку сыгранного хода. Потеря сантипешек считается только для нематовых оценок. Грубая ошибка — потеря от 150 сантипешек или допущенный по эталону мат из позиции, где эталон мог его избежать. Для стабильности отчёт сравнивает два предела глубины, указывает фактически достигнутую глубину и фиксирует смену хода, сдвиг оценки и смену матовой оценки. Оценки эталона и тестовые метки дают диагностические показатели. Результат с меткой мата проверяется второй оценкой для выбранного хода.

### SPRT через fastchess

Для небольшого прогона и проверки интеграции подходит команда ниже. Версия fastchess в первом прогоне — `v1.8.3-alpha`. Для исследования силы заранее фиксируйте отдельную широкую книгу, её SHA-256, число пар, контроль времени, гипотезы и правило остановки. Подбирайте размер выборки по чувствительности теста с учётом дисперсии пар и повторяйте прошедшие тесты при большем равном контроле. LLR между границами означает, что исход проверки статистически не определён.

~~~bash
mkdir -p runs/sprt-smoke
fastchess \
  -engine cmd=.build/enhanced "option.FrishFish Verify Fail High=true" name=Enhanced \
  -engine cmd=.build/classic name=Classic \
  -each nodes=12000 tc=60+1 option.Hash=16 option.Threads=1 \
  -openings file=data/openings.pgn format=pgn order=sequential \
  -rounds 4 -repeat -concurrency 1 \
  -sprt elo0=0 elo1=5 alpha=0.05 beta=0.05 model=logistic \
  -pgnout file=runs/sprt-smoke/games.pgn
~~~

Контроль `tc` в этой команде позволяет fastchess контролировать время. Для теста на фиксированном времени с тем же лимитом для обоих движков используйте `st` вместо `nodes` и `tc`.

[Протокол и результаты первого этапа](results/initial/README.md)
