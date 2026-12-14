# Проверки режимов FrishFish

Тест UCI запускает пять режимов в одном процессе, проверяет возврат к Classic и независимо перебирает ответы защиты в мате Легаля. Кроме того, он проверяет ограничение `searchmoves`, соблюдение доли узлов, отказ от исключённой ловушки, распознавание ответа соперника, проверочный проход Deep Analysis и вызов PUCT.

В трёх задачах с ферзём и королём режим Tactical при горизонте пять ходов вывел следующие доказательства. Это число узлов предварительного AND-OR-поиска, включая проверки меньших глубин.

| Задача | Узлов | Конечных ветвей в доказательстве |
| --- | ---: | ---: |
| Мат в 3 хода | 1 438 | 1 |
| Мат в 4 хода | 33 300 | 5 |
| Мат в 5 ходов | 182 692 | 5 |

Тест выдерживает более низкий лимит и в таком случае проверяет продолжение основного поиска без заявления о найденном доказательстве.

## Протокол сравнений

Прогоны предназначены для проверки режимов и диагностических метрик. При четырёх партиях на режим доверительный интервал слишком широк для оценки силы. Предыдущий [протокол SPRT](../../README.md#sprt-через-fastchess) подходит для большого исследования с отдельной дебютной книгой и заранее выбранными гипотезами.

Из директории `frishfish/` запустите отдельно каждый режим с одинаковым бюджетом. Для проверки влияния дополнительного времени повторите матчи с `--candidate-multiplier 2` в отдельную директорию.

~~~bash
for mode in Tactical Trap Deep_Analysis Experimental Ultimate; do
  python compare.py .build/classic .build/enhanced --mode "$mode" --pairs 2 --budget 4000 --out "runs/modes-$mode"
  python suite.py .build/enhanced .build/classic --mode "$mode" --out "runs/modes-suite-$mode.json"
done
~~~

## Результаты

Linux x64, GCC 14.2.0, AMD EPYC 9V74, `x86-64-avx2`, один поток, Hash 16 MiB. Коммит Stockfish, SHA-256 бинарников и патчей зафиксированы в манифестах. [Classic](classic.json) · [FrishFish](enhanced.json)

Для каждого режима сыграны две пары партий с обменом цветами. В таблице победы, ничьи и поражения указаны со стороны режима FrishFish. Столбец fastchess содержит отдельный прогон из четырёх пар, по 12 000 узлов каждому движку.

| Режим | 4 000 / 4 000 узлов | 8 000 / 4 000 узлов | fastchess | LLR |
| --- | --- | --- | --- | ---: |
| Tactical | [0 / 2 / 2](equal-Tactical/summary.json) | [1 / 3 / 0](double-Tactical/summary.json) | [2 / 4 / 2](sprt-Tactical/fastchess.log) | −0,00 |
| Trap | [1 / 2 / 1](equal-Trap/summary.json) | [2 / 2 / 0](double-Trap/summary.json) | [2 / 4 / 2](sprt-Trap/fastchess.log) | −0,05 |
| Deep Analysis | [0 / 2 / 2](equal-Deep_Analysis/summary.json) | [2 / 2 / 0](double-Deep_Analysis/summary.json) | [0 / 2 / 6](sprt-Deep_Analysis/fastchess.log) | −0,06 |
| Experimental | [1 / 2 / 1](equal-Experimental/summary.json) | [0 / 2 / 2](double-Experimental/summary.json) | [1 / 5 / 2](sprt-Experimental/fastchess.log) | −0,04 |
| Ultimate | [0 / 2 / 2](equal-Ultimate/summary.json) | [1 / 3 / 0](double-Ultimate/summary.json) | [2 / 4 / 2](sprt-Ultimate/fastchess.log) | −0,00 |

Ни один LLR не достиг границы ±2,94. Выборки слишком малы для вывода о силе. Асимметричные результаты включают эффект дополнительных узлов. Общая книга используется для сравнений, а каталог Trap проверяется отдельно на позициях с приманками.

В наборе из девяти позиций при лимите 50 000 узлов все режимы нашли четыре из четырёх размеченных тактических и защитных ходов. По метрике точного мата Deep Analysis и Experimental решили четыре из четырёх задач, Classic, Tactical, Trap и Ultimate — три из четырёх. Отдельные доказательства Tactical в таблице выше используют больший лимит предварительного поиска и горизонт пять ходов. [Classic](suite-Classic.json) · [Tactical](suite-Tactical.json) · [Trap](suite-Trap.json) · [Deep Analysis](suite-Deep_Analysis.json) · [Experimental](suite-Experimental.json) · [Ultimate](suite-Ultimate.json)

Для воспроизведения fastchess используйте команду из общего протокола с `-rounds 4`. У первого движка замените параметр проверки на `"option.FrishFish Mode=Tactical"` или имя другого тестируемого режима. Использована версия `v1.8.3-alpha` и границы гипотез 0 и +5 Elo.
