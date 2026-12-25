# Аудит отладочного вывода данных и раздувания логов

**Дата:** 2026-12-25

## Область и методика

Проверены исходники пакетов:

- `dasmixer-core/src/dasmixer`
- `dasmixer-gui/src/dasmixer`
- `dasmixer-cli/src/dasmixer`

Искались:

- `print(...)` и другие неконтролируемые выводы (`sys.stderr` и т.п.);
- вызовы `logger`, `log`, `_seqfixer_log` на уровнях `DEBUG`, `INFO`, `WARNING`/`WARN`, `ERROR`, `EXCEPTION`;
- отдельно — случаи вывода целых `DataFrame`, больших списков/словарей, параметров запросов и построчный вывод данных в циклах.

Учтено, что `AppConfig.log_level` по умолчанию равен `INFO` (`dasmixer-core/src/dasmixer/api/config.py:103`). Поэтому `WARNING`/`INFO` видны при стандартных настройках, `DEBUG` — при включённом уровне `DEBUG`; воркер `identification_processor` берёт уровень из того же `AppConfig.log_level`.

## Краткая сводка

| Приоритет | Уровень | Место | Что выводится | Риск |
|---|---|---|---|---|
| **P0** | `WARNING` | `dasmixer-gui/src/dasmixer/gui/views/tabs/samples/import_handlers.py:310` | `logger.warn(batch)` — **целиком DataFrame батча идентификаций** | Видно при стандартном `INFO`, раздувает лог на каждом батче |
| **P0** | stdout (`print`) | `dasmixer-core/src/dasmixer/api/inputs/peptides/novor.py:64` | `print(proforma)` на каждую строку при импорте Novor | Безусловный поток строк в stdout, не зависит от уровня логов |
| **P1** | `DEBUG` | `lfq.py:57,180`, `table_importer.py:227`, `import_handlers.py:320`, `toolmatch_report/report.py:113,150`, `PeptideShaker.py:126` | Полные `DataFrame` целиком | Большой объём при `DEBUG` |
| **P1** | `DEBUG` | `peptide_ion_plot_view.py:100` | `plot_data` целиком: полные массивы `mz`/`intensity` | Тысячи чисел на каждый график |
| **P1** | `DEBUG` | `joined_peptide_data_mixin.py:398-399,582-583`, `protein_mixin.py:281` | SQL-запрос и его параметры (известный первый случай) | Частый hot-path, много повторяющихся строк |
| **P1** | `INFO` | `MaxQuantProject/importer.py:146` | Список `processed_raw_names` | Потенциально длинный список, видно при `INFO` |
| **P2** | `DEBUG`/`INFO` | `PLGS.py:36,50`, `PeptideShaker.py:114`, `ion_match.py:165`, `identification_processor.py:358,381`, `map_identifications.py:14` | Построчный/поцикловый вывод данных | Много строк на пептид/идентификацию |
| **P2** | `DEBUG` (legacy) | `seqfixer_utils.py:66,69,74,78,139,165`, `lic.py:19` | Параметры, последовательности, списки вариантов в циклах | Сейчас в рантайме не вызываются (см. ниже), но при использовании дадут комбинаторный шум |
| **P3** | `WARNING`/`INFO` | `PeptideShaker.py:58`, `lfq.py:99`, `sempai/algorithms.py:90,145,149`, `sempai/sample.py:204`, `sempai/protein.py:515`, `sempai/utils.py:224` | Потенциально массовые предупреждения на элементы циклов | Не дамп данных, но раздувание при массовых ошибках/краевых случаях |

---

## 1. Критичные случаи: `WARNING`/`INFO` и безусловный `print`

### 1.1. `logger.warn(batch)` — целый `DataFrame` на уровне `WARNING`
> Fixed
**Файл:** `dasmixer-gui/src/dasmixer/gui/views/tabs/samples/import_handlers.py:310`

```python
async for batch in parser.parse_batch(batch_size=batch_size):
    logger.warn(batch)
    batch = pd.merge(...)
    ...
    logger.debug(batch)        # строка 320
    logger.debug(batch.columns) # строка 321
```

- `batch` — `DataFrame` с идентификациями; размер батча задаётся `AppConfig.identification_batch_size` (по умолчанию `5000` строк).
- Вызов происходит на **каждом батче** при импорте идентификаций через GUI.
- Уровень `WARNING` (через устаревший алиас `logger.warn`) виден при стандартном `log_level="INFO"`.
- Дополнительно на `DEBUG` тот же батч выводится ещё раз в строках 320–321; рядом в строке 303 закомментирован `# logger.debug(spectra_mapping)`.

**Итог:** самый серьёзный найденный случай — полный дамп `DataFrame` на уровне, включённом по умолчанию.

### 1.2. `print(proforma)` — безусловный вывод на каждую строку Novor
> Fixed
**Файл:** `dasmixer-core/src/dasmixer/api/inputs/peptides/novor.py:64`

```python
@staticmethod
def _to_canonical(proforma: str) -> str:
    print(proforma)
    return ''.join([x[0] for x in parse(proforma)[0]])
```

Вызывается из `NovorImporter.transform_df()` через `df['sequence'].apply(self._to_canonical)` (строка 71). Парсер `NovorImporter` зарегистрирован в `dasmixer-core/src/dasmixer/api/inputs/__init__.py:92`.

- Для каждой строки импортируемого файла Novor печатается ProForma-последовательность в stdout.
- Не зависит от `log_level`, `log_to_file` и настроек логгера.
- Может засорять консоль/поток вывода при импорте больших файлов.

### 1.3. `logger.info` со списком имён файлов

**Файл:** `dasmixer-core/src/dasmixer/api/inputs/complex/MaxQuantProject/importer.py:146`

```python
logger.info(f"Processed raw names: {processed_raw_names}")
```

- `processed_raw_names` — список обработанных raw-файлов; на `INFO` выводится целиком.
- Это не `DataFrame`, но при большом числе raw-файлов строка может быть длинной; уровень `INFO` виден по умолчанию.

### 1.4. Безусловный `print` в stderr только при ошибке

**Файл:** `dasmixer-core/src/dasmixer/api/calculations/spectra/identification_processor.py:399`

```python
print(
    f"[dasmixer worker pid={os.getpid()}] ERROR ident_id={ident_id} "
    f"spectre_id={spectre_id} seq={sequence!r}: {exc}\n{tb_str}",
    file=sys.stderr, flush=True,
)
```

- Не является отладочным выводом данных в обычном режиме, но дублирует `log.error(...)` выше (строка 394) и пишет полный traceback в stderr безусловно, независимо от настроек логгера.
- При массовых ошибках в батче может сильно раздувать stderr.

### 1.5. Потенциально массовые `WARNING` в циклах

Не дампы `DataFrame`, но способны заметно раздувать лог при массовых проблемах:

| Место | Уровень | Что происходит |
|---|---|---|
| `PeptideShaker.py:58` | `WARNING` | `pyro-term at wrong residue in {sequence}` в `to_proforma`, вызывается на каждую строку при `get_merged_data()` (строка 86) |
| `lfq.py:99` | `WARNING` | `No FASTA sequence for protein ...` на каждый белок без FASTA |
| `sempai/algorithms.py:90` | `WARNING` | `No theoretical peptides passed filters` на каждый белок при расчёте emPAI |
| `sempai/algorithms.py:145,149` | `WARNING` | Ошибка ML-модели на каждый вызов расчёта |
| `sempai/sample.py:204` | `WARNING` | `Coverage calculation failed for ...` на каждый белок в цикле |
| `sempai/protein.py:515` | `WARNING` | `Alignment failed for peptide ...` на каждый пептид в цикле |
| `sempai/utils.py:224` | `WARNING` | `Error calculating features for {sequence}` на каждую последовательность |

Отдельно: `sempai/prediction.py:290-410,472,541` пишет 7–12 строк уровня `INFO` на каждый вызов предсказания параметров. В обычном LFQ этот путь не вызывается, но при использовании `predict_and_apply_parameters`/`optimize_parameters` по белкам это даст много `INFO`-строк.

---

## 2. Полные `DataFrame` и большие структуры на `DEBUG`

### 2.1. Полные `DataFrame`

| Файл:строка | Что выводится | Контекст / частота |
|---|---|---|
| `dasmixer-core/src/dasmixer/api/calculations/proteins/lfq.py:57` | `logger.debug(idents)` — `DataFrame` идентификаций белков | один раз на каждый расчёт LFQ по образцу |
| `dasmixer-core/src/dasmixer/api/calculations/proteins/lfq.py:180` | `logger.debug(all_res)` — полный объединённый `DataFrame` результатов | один раз на каждый расчёт LFQ по образцу |
| `dasmixer-core/src/dasmixer/api/calculations/proteins/lfq.py:181-182` | `logger.debug('ALL_RES:')`, `logger.debug(all_res.columns)` | список колонок рядом с полным дампом |
| `dasmixer-core/src/dasmixer/api/inputs/peptides/table_importer.py:227` | `logger.debug(result)` — весь `DataFrame` после переименования колонок | вызывается в `remap_columns()`: и на каждом батче в `parse_batch()` (строка 436), и на **всём листе** в `validate()` (строка 455) |
| `dasmixer-core/src/dasmixer/api/inputs/peptides/table_importer.py:225` | `logger.debug(f'rename cols: {rename_cols}')` — словарь переименований | рядом с дампом; меньше по объёму |
| `dasmixer-gui/src/dasmixer/gui/views/tabs/samples/import_handlers.py:320` | `logger.debug(batch)` — объединённый `DataFrame` батча | каждый батч импорта |
| `dasmixer-gui/src/dasmixer/gui/views/tabs/samples/import_handlers.py:321` | `logger.debug(batch.columns)` | каждый батч импорта |
| `dasmixer-core/src/dasmixer/api/inputs/peptides/PeptideShaker.py:126` | `logger.debug("bad_pfs:\n%s", bad_pfs.to_markdown(index=False))` | **полный** `bad_pfs` без ограничения `head()` в markdown; может быть очень большим |
| `dasmixer-core/src/dasmixer/api/inputs/peptides/PeptideShaker.py:137` | `logger.debug("result head:\n%s", result.head(10).to_markdown(index=False))` | 10 строк, но широкий markdown; вызывается в `parse_batch` |
| `dasmixer-core/src/dasmixer/api/inputs/peptides/PeptideShaker.py:146` | `logger.debug("sheet_df head:\n%s", sheet_df.head(10).to_markdown(index=False))` | 10 строк markdown; вызывается в `parse_batch` |
| `dasmixer-core/src/dasmixer/api/inputs/peptides/PeptideShaker.py:135-136,142-143` | `rename_cols`, `result.columns`, список совпавших колонок | метаданные, умеренный объём |
| `dasmixer-core/src/dasmixer/reports/toolmatch_report/report.py:113` | `logger.debug(proteins_for_id)` — `DataFrame` группировки всех идентификаций по белкам | построение отчёта на полном наборе данных |
| `dasmixer-core/src/dasmixer/reports/toolmatch_report/report.py:150` | `logger.debug(anls)` — `DataFrame` всех уникальных `seq/tool` | построение отчёта на полном наборе данных |
| `dasmixer-core/src/dasmixer/reports/toolmatch_report/report.py:161` | `logger.debug(params)` — параметры отчёта | умеренно, но в паре с дампами выше |

### 2.2. Большие списки/массивы (не `DataFrame`, но крупные данные)

| Файл:строка | Что выводится | Контекст / частота |
|---|---|---|
| `dasmixer-gui/src/dasmixer/gui/views/tabs/peptides/peptide_ion_plot_view.py:100` | `logger.debug(f"plot_data: {plot_data}")` | `plot_data` содержит `mz` и `intensity` — **полные списки точек спектра** (`get_spectrum_plot_data` возвращает `mz_array.tolist()` / `intensity_array.tolist()` в `plot_mixin.py:249-251`), а также `charges`, `sequences`, `headers`, `spectrum_info`. Выводится на каждый график |
| `dasmixer-core/src/dasmixer/api/inputs/peptides/PeptideShaker.py:114` | `logger.debug("pf=%s", pf)` | внутри `for _, row in df.iterrows()` (строки 112-121): список ProForma-вариантов с теоретическими массами **на каждую строку** `get_merged_data()` |
| `dasmixer-core/src/dasmixer/api/calculations/spectra/plot_flow.py:18` | `logger.debug(spectrum_info)` | сейчас это небольшой dict из 5 скалярных полей (`seq_no`, `scans`, `rt`, `pepmass`, `charge`), но вызывается на каждый график; низкий риск |
| `dasmixer-core/src/dasmixer/api/calculations/proteins/sempai/sample.py:243-249` | `logger.debug(... raw_vals[:5], normalized[:5] ...)` | срезы по 5 значений на каждый метод/образец; ограничено, низкий риск |
| `dasmixer-core/src/dasmixer/api/calculations/peptides/matching.py:46` | `logger.debug(f"Tool settings: {tool_settings}")` | находится в устаревшей `select_preferred_identifications`; текущий путь использует `calculate_preferred_identifications_for_file` |

### 2.3. Известный первый случай: SQL-запрос и параметры

| Файл:строка | Что выводится | Контекст |
|---|---|---|
| `dasmixer-core/src/dasmixer/api/project/mixins/joined_peptide_data_mixin.py:398-399` | `logger.debug(query)`, `logger.debug(params)` | `count_joined_peptide_data()` — на каждый подсчёт с фильтрами |
| `dasmixer-core/src/dasmixer/api/project/mixins/joined_peptide_data_mixin.py:582-583` | `logger.debug(query)`, `logger.debug(params)` | `get_joined_peptide_data()` — на каждую загрузку/фильтр/экспорт таблицы |
| `dasmixer-core/src/dasmixer/api/project/mixins/protein_mixin.py:281` | `logger.debug(f"{query} {params}")` | `get_protein_identifications()` |

Это не дамп `DataFrame`, но SQL-строка с большим числом `AND ... IN (...)` и кортеж параметров повторяются на каждом запросе таблиц/фильтров; при `DEBUG` это один из основных источников шума. Это тот самый известный случай «вывод параметров запросов».

---

## 3. Построчный / поцикловый `DEBUG`-вывод данных

Эти места не печатают целый `DataFrame`, но выводят данные на каждый элемент цикла/вызова и при `DEBUG` могут дать очень большой объём строк.

| Файл:строка | Уровень | Что выводится | Контекст |
|---|---|---|---|
| `dasmixer-core/src/dasmixer/api/inputs/peptides/PLGS.py:36` | `DEBUG` | `logger.debug(ptm_str)` — строка PTM | `get_modified_sequence()` вызывается через `transform_df()` (строка 98) для каждой строки; фактически вывод на каждый пептид |
| `dasmixer-core/src/dasmixer/api/inputs/peptides/PLGS.py:50` | `DEBUG` | `PTM mismatch @ ...` | на каждое несовпадение PTM в строке |
| `dasmixer-core/src/dasmixer/api/inputs/peptides/PeptideShaker.py:114` | `DEBUG` | `pf=%s` (список вариантов PTM) | на каждую строку в `for _, row in df.iterrows()` |
| `dasmixer-core/src/dasmixer/api/calculations/spectra/ion_match.py:165` | `DEBUG` | `params` и `sequence` | внутри `match_predictions()`, вызывается многократно на одну идентификацию (`identification_processor.py:156,194,216,224,258`), а также из `coverage_worker.py:86,175`, `protein_map_worker.py:80,295`, `plot_flow.py:31` |
| `dasmixer-core/src/dasmixer/api/calculations/spectra/identification_processor.py:358,381` | `DEBUG` | `ENTER ...` и `DONE ...` на каждую идентификацию | две строки на каждый элемент батча; воркер пишет их в свой/per-PID лог при `log_to_file` и `log_level=DEBUG` |
| `dasmixer-core/src/dasmixer/api/calculations/proteins/map_identifications.py:14` | `DEBUG` | `incorrect peptide? {peptide} in {seq}` | внутри цикла по пептидам; выводит **полную последовательность белка** на каждый несопоставленный пептид |
| `dasmixer-core/src/dasmixer/api/calculations/proteins/sempai/algorithms.py:228-231,278-281` | `DEBUG` | счётчики отфильтрованных NaN/None | мелкие сообщения, но на каждый расчёт белка/метода; низкий/средний риск |
| `dasmixer-core/src/dasmixer/api/calculations/proteins/sempai/prediction.py:290-410` | `INFO` | старт/шаги/фильтры/завершение предсказания параметров | 7–12 `INFO`-строк на каждый вызов `predict_parameters_from_observations`; при массовом использовании по белкам — заметный шум |
| `dasmixer-core/src/dasmixer/api/inputs/peptides/table_importer.py:225` | `DEBUG` | `rename cols: {rename_cols}` | на каждый батч/валидирование, рядом с полным дампом `result` |

### 3.1. Legacy-код с потенциально комбинаторным выводом

| Файл:строка | Что выводится | Статус |
|---|---|---|
| `dasmixer-core/src/dasmixer/utils/seqfixer_utils.py:66,69,74,78` | `positions`, `c_term`, `n_term`, `params`, `seq_proforma` в `get_sequence_version()` | Функция `PossibleSequenceCreator.get_sequence_version` и `get_possible_ptm` в текущем репозитории не вызываются (поиск ссылок находит только сам файл и `if __name__ == '__main__'` в строке 174). При возврате к использованию это даст вывод на каждую комбинацию PTM |
| `dasmixer-core/src/dasmixer/utils/seqfixer_utils.py:139,165` | `split_seq`, `seq_adds`, `pos_seq`, `theor_diff` в `get_possible_ptm()` / цикле по комбинациям | там же; потенциально комбинаторный объём |
| `dasmixer-core/src/dasmixer/utils/lic.py:19` | `seq` и полный список `variants` (до `2^7 = 128` последовательностей на пептид) | `get_leucine_combinations` в текущем репозитории не вызывается (только определение в файле) |

> Примечание: `seqfixer_utils` всё ещё импортируется другими модулями, но только ради констант/классов (`DEFAULT_PTM_CODES`, `PTMS`, `FixedPTM`, `PossiblePTMPosition`, `reload_ptms`). Отладочные `logger.debug` внутри `get_possible_ptm`/`get_sequence_version` в текущем рантайме не активны, но остаются потенциальной миной при повторном использовании.

---

## 4. Прочие факты и что не является проблемой

- `warnings.warn(...)` (предупреждения Python) не является логированием и в отчёт как источник раздувания логов не включён.
- Учебные примеры в docstring (`>>> print(...)` в `inputs/registry.py`, `mgf.py`, `novor.py` и др.) и закомментированный `# print(s)` в `PiPrimeNovo.py:87` не считаются рантайм-выводом.
- `seqfixer_utils.py:183` (`print(res)`) и `MaxQuantProject/mqpar_parser.py:125` (`print(get_paths_from_mqpar(...))`) находятся под `if __name__ == '__main__'` и в обычном импорте не выполняются.
- В корневых демо/скриптах `pipeline.py`, `export_workflow.py`, `scripts/inspect_spectra.py` есть `print(...)`; это отдельные служебные скрипты, а не рантайм пакетов. В `scripts/inspect_spectra.py` при ручном запуске печатаются срезы массивов и `all_params` (строки 57, 69, 75, 78) — это ожидаемое поведение отладочного скрипта.
- Большинство остальных `INFO`/`WARNING` в коде (например, `Added {len(...)} spectra/proteins/identifications`, `Cleared ...`, `Project saved ...`, пути файлов, коды/имена инструментов) выводят скаляры/счётчики и не являются дампом данных.
- Отдельный случай `logger.warn(batch)` в `import_handlers.py:310` — единственный найденный полный `DataFrame` на уровне `WARNING`/`INFO`. Остальные полные `DataFrame` находятся на `DEBUG`.

## 5. Что чистить в первую очередь (рекомендация по итогам анализа)

1. `import_handlers.py:310` — убрать `logger.warn(batch)` или заменить на `len(batch)`/`batch.shape`; строки 320–321 тоже перевести на размеры/колонки (или убрать).
2. `novor.py:64` — удалить безусловный `print(proforma)`.
3. `lfq.py:57,180-182`, `table_importer.py:227`, `toolmatch_report/report.py:113,150`, `PeptideShaker.py:126`, `peptide_ion_plot_view.py:100` — не логировать полные объекты; максимум `shape`/`columns`/несколько строк.
4. `joined_peptide_data_mixin.py:398-399,582-583`, `protein_mixin.py:281` — выводить query/params только на отдельном `TRACE`-уровне либо сокращать до длины/числа параметров.
5. Построчные `DEBUG`-выводы (`PLGS.py`, `PeptideShaker.py:114`, `ion_match.py:165`, `identification_processor.py:358,381`, `map_identifications.py:14`) — убрать или сделать условными/агрегированными.
