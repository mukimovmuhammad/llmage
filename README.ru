# llmimg

[English README](README.md)

Открытая Python-библиотека, которая превращает изображения в
**сверхкомпактный текстовый формат** `.llmage` — и обратно. Любая текстовая
LLM может «увидеть» картинку как короткую строку текста и сгенерировать новое
изображение, используя только текстовые токены.

```bash
pip install llmimg==0.2.0
```

[![CI](https://github.com/mukimovmuhammad/llmage/actions/workflows/ci.yml/badge.svg)](https://github.com/mukimovmuhammad/llmage/actions/workflows/ci.yml)
[![Publish](https://github.com/mukimovmuhammad/llmage/actions/workflows/publish.yml/badge.svg)](https://github.com/mukimovmuhammad/llmage/actions/workflows/publish.yml)

Требуется Python 3.10+; обязательные зависимости — только **Pillow** и
**NumPy**. CLI, веб-плейграунд и MCP-сервер используют стандартную библиотеку.

---

## Быстрый старт

```python
import llmimg

# 1. Фото → текст («глаза» для LLM)
data = llmimg.encode("photo.jpg", size=(64, 64), colors=16, save_to="photo.llmage")
print(data)

# 2. Текст → фото («руки» для LLM)
img = llmimg.decode("photo.llmage", upscale=8, output_path="result.png", seed=7)

# 3. Готовый системный промпт для любой текстовой LLM
prompt = llmimg.get_prompt(style="realistic")
```

## Формат `.llmage` (версия 1.1)

Одна строка из трёх секций, разделённых `|`:

```
S:<ширина>x<высота>|P:<буква>=#rrggbb,...|<строки>
```

| Секция | Пример | Значение |
| --- | --- | --- |
| `S` | `S:64x64` | базовая сетка 64×64 = 4096 ячеек; `1 ≤ W,H ≤ 4096` |
| `P` | `P:a=#87ceeb,b=#2d5a27` | до 52 цветов, привязанных к буквам `a–z`, `A–Z` |
| `D` | `16a,6a,4b,6a/...` | строки сверху вниз; RLE-серии через `,`, строки через `/` |

**RLE-серия** — `<количество><буква>[модификаторы]`:

- `16a` — 16 пикселей цвета `a` (обычная плоская заливка);
- `4b*` — процедурная текстура (листва, кора, трава, облака);
- `6a~` — мягкий градиент / сглаживание (небо, вода, тени).

**Правила:** между сериями ставьте запятую (`6a,4b*,10a`, а не `6a4b*`); в
каждой строке сумма количеств должна быть равна ширине `W`; строк должно быть
ровно `H`; палитра обычно 8–16 цветов.

**Расширения формата 1.1** (необязательные, обратно совместимые):

- **Материалы:** `*g` трава, `*f` листва, `*w` вода, `*b` кирпич, `*s` небо;
  комбинируются с `~`: `6c*f~`.
- **Прозрачность:** цвета палитры могут быть `#rrggbbaa` (alpha `00`…`ff`);
  при любой alpha < 255 `decode()` возвращает RGBA-изображение.
- **Анимация:** кадры разделяются `;` в секции данных; каждый кадр содержит
  все `H` строк.
- **Макросы:** после данных можно добавить `|R:имя=серии;...` и ссылаться
  `@имя` или `N@имя` (повторить `N` раз); поддерживаются вложенные макросы.

Пример (дерево, 16×16):

```
S:16x16|P:a=#87ceeb,b=#2d5a27,c=#7cb342,d=#4a3520,e=#4caf50|16a/16a/16a/5a,6c,5a/4a,8c,4a/3a,10c,3a/2a,12c,2a/1a,14c,1a/1a,6c,2b,6c,1a/1a,6c,2b,6c,1a/1a,14c,1a/2a,12c,2a/4a,8c,4a/7a,2d,7a/7a,2d,7a/16e
```

Макросы — одна и та же стена шесть раз и крыша (всего 6 строк):

```
S:16x6|P:a=#f4d03f,b=#2c3e50,c=#e74c3c|@wall/@wall/@wall/@wall/@wall/@roof|R:wall=2b,12a,2b;roof=4c,8c,4c
```

Полная грамматика, семантика модификаторов, таблица стоимости токенов и
правила строгой/мягкой проверки: [docs/FORMAT_SPEC.md](docs/FORMAT_SPEC.md).

## API

### `llmimg.encode(image, size=(64, 64), colors=16, save_to=None, max_chars=None, dither="none", quantizer="mediancut", seed=0, macros=False) -> str`

Кодирует изображение (путь или `PIL.Image`) в `.llmage`.

- `size` — максимальная базовая сетка `(ширина, высота)`.
- `colors` — размер палитры, 1–52 (по умолчанию 16).
- `save_to` — необязательный файл для сохранения текста.
- `max_chars` — бюджет символов: подбирает сетку (с сохранением пропорций) и
  палитру, оценивая кандидатов по MSE; `ValueError`, если ничего не влезает.
- `dither` — `none` / `floyd`; `quantizer` — `mediancut` / `kmeans` / `octree`
  (k-means++ воспроизводим при заданном `seed`).
- `macros=True` — вынести повторяющиеся серии в секцию `R:` (по умолчанию
  выключено, старый вывод не меняется).

### `llmimg.decode(llmage_data, upscale=8, output_path="result.png", seed=None, frame=0, strict=False) -> PIL.Image`

Декодирует `.llmage` (строку, байты или путь к файлу).

- `upscale` — коэффициент увеличения (64×64 → 512×512 при `upscale=8`).
- `output_path` — файл для сохранения (по умолчанию `result.png`; `None` —
  не сохранять).
- `seed` — seed процедурных текстур; одинаковый `seed` даёт идентичный рендер.
- `frame` — номер кадра для анимации (с `0`; отрицательные индексы с конца;
  выход за диапазон → `ValueError`).
- `strict=True` — сначала вызывает `validate()` и выбрасывает
  `LlmageParseError`, если документ содержит ошибки (предупреждения
  допустимы). По умолчанию декодер мягкий и исправляет типичные ошибки LLM.
- Возвращает `PIL.Image` (RGB, либо RGBA при наличии прозрачности).

### Анимация

- `encode_animation(frames_or_gif, size=(64, 64), colors=16, ..., macros=False)`
  — создаёт анимированный `.llmage` с общей палитрой (`;`-кадры).
- `decode_animation(data, upscale=8, output_path=None, seed=None, duration=100,
  loop=0, format=None, strict=False)` — возвращает все кадры и умеет
  сохранять анимированный GIF (255 цветов + прозрачность), APNG (`.png` /
  `.apng`) или WebP (lossless).

### `llmimg.get_prompt(style="realistic") -> str`

Системный промпт для любой текстовой LLM (ChatGPT, Claude, DeepSeek, Qwen…)
с правилами формата, расширениями 1.1 и двумя проверенными примерами (дерево
и пейзаж). Стили: `realistic` (по умолчанию), `artistic`, `anime`,
`cyberpunk`, `minimal`, `isometric`, `pixel`, `watercolor`, `cartoon`,
`fantasy`, `surreal`, `noir`, `pastel`, `lowpoly`, `3d_render`, `vaporwave`,
`gaming`.

### `llmimg.validate(llmage_data) -> ValidationReport`

Проверяет структуру и возвращает отчёт: `ok`, `width`, `height`, `colors`,
`rows`, `runs`, `chars`, `frames`, `macros`, `materials`, `has_alpha`,
`errors`, `warnings` (`to_dict()` для JSON, `summary()` для строки).
Ошибки: плохие секции S/P, число/сумма строк, неизвестные буквы/макросы,
нулевые количества, склеенные серии, перевёрнутые токены, циклы макросов,
недопустимые модификаторы, мусор. Предупреждения: неиспользуемые буквы или
макросы, 3-значный hex, непрозрачная 8-значная alpha, отсутствие `P:`.

### `llmimg.normalize(llmage_data) -> str`

Исправляет типичные ошибки LLM (склеенные/перевёрнутые серии, неверные
ширины, пропущенные строки, неизвестные буквы), раскрывает макросы, удаляет
неиспользуемые цвета и выдаёт каноническую однострочную запись (канонические
модификаторы, alpha-hex, `;`-кадры). Неверные заголовки → `LlmageParseError`.

### `llmimg.compare(a, b, resize=True) -> QualityReport`

Сравнивает два изображения (пути или `PIL.Image`): PSNR, SSIM (среднее по
RGB-каналам, окно 7×7), MSE, MAE. При разных размерах и `resize=True` второе
изображение масштабируется Lanczos; `resize=False` → `ValueError`.

Бенчмарк `.llmage` против JPEG/WebP при равных бюджетах:

```bash
python benchmarks/benchmark.py              # синтетическое демо-изображение
python benchmarks/benchmark.py photo.jpg --budgets 1000,2000,4000 --json
```

## CLI

Устанавливается как `llmimg` (также `python -m llmimg`):

```bash
llmimg encode photo.jpg -o photo.llmage --size 64x64 --colors 16
llmimg encode photo.jpg --size 128x128 --max-chars 2000 --macros -o small.llmage
llmimg decode photo.llmage -o photo.png --upscale 8 --seed 7 --strict
llmimg encode-anim f1.png f2.png f3.png --size 32x32 -o anim.llmage
llmimg decode anim.llmage --animation -o anim.gif   # или .png (APNG) / .webp
llmimg decode anim.llmage --frame 2 -o frame2.png
llmimg validate photo.llmage            # --json для машинного вывода
llmimg normalize broken.llmage -o fixed.llmage   # '-' читает stdin; --check
llmimg info photo.llmage
llmimg prompt --style anime -o prompt.txt
llmimg web                              # локальный плейграунд (--port, --no-browser)
llmimg mcp                              # MCP-сервер stdio (также llmimg-mcp)
```

Коды выхода: `0` — успех, `1` — невалидный `.llmage` / ошибка обработки,
`2` — ошибка аргументов или ввода-вывода. Полное описание:
[docs/CLI.md](docs/CLI.md).

## Веб-плейграунд, MCP и VS Code

- **Веб-плейграунд:** `llmimg web` поднимает локальный сервер на
  `http://127.0.0.1:8000/` (статическая страница входит в пакет). В браузере:
  live-валидация, нормализация, рендер PNG/RGBA/GIF, кодирование изображения
  в `.llmage` с бюджетом, дизерингом, квантайзерами и макросами, примеры
  формата 1.1 и галерея. Подробности и HTTP API: [web/README.md](web/README.md).
- **MCP-сервер:** `llmimg-mcp` (или `llmimg mcp`, `python -m llmimg.mcp_server`)
  — JSON-RPC 2.0 по stdio без сторонних SDK. Инструменты: `encode`, `decode`
  (PNG/RGBA/GIF, `save_to`), `validate` (JSON), `normalize`, `get_prompt`.
  Настройка для Claude Desktop, Cursor и OpenCode: [docs/MCP.md](docs/MCP.md).
- **VS Code:** расширение в [editors/vscode/](editors/vscode/) — подсветка
  синтаксиса `.llmage` (секции, палитра/hex, материалы, макросы, кадры,
  ошибки в перевёрнутых сериях), сниппеты, конфигурация языка и команда
  «llmimg: Open web playground».

## Галерея и примеры

- `examples/gallery/` — готовые `.llmage`-работы с PNG: `cat`, `house`, `tree`.
- `examples/generators/` — детерминированные генераторы (`make_cat.py`,
  `make_house.py`, `make_tree.py`, `make_sunset.py`), у каждого `build(out_dir)`.
- `img.llmage` + `img.png` — закат 512×512, записанный как **читаемый
  многострочный файл** (по строке сетки на строку).
- `examples/demo.py` — полный цикл на синтетическом пейзаже.

```bash
python examples/generators/make_cat.py
python examples/generators/make_sunset.py
python examples/demo.py
```

Многострочная запись: пробелы и переводы строк между секциями, цветами и
сериями игнорируются, поэтому `.llmage` не обязан быть одной длинной строкой.
`S` — это базовая сетка, а не размер PNG: `S:512x512` при `upscale=1` даёт
512×512; обычные `S:64x64` при `upscale=8` дают те же 512×512, но примерно в
10 раз меньшим объёмом текста.

## AI-навык (`@llimage`)

В репозитории лежит универсальный навык `.opencode/skills/llimage/SKILL.md`
для OpenCode и других ИИ-агентов (Claude, ChatGPT, Cursor, Gemini): правила
формата, проверенные примеры, сценарии, диагностика и готовый универсальный
промпт. Установка для всех проектов OpenCode:

```bash
cp -r .opencode/skills/llimage ~/.config/opencode/skills/
```

Затем упомяните `@llimage` в запросе. Вне OpenCode вставьте раздел
«Universal prompt» из навыка в своего ИИ и отрендерите результат через
`llmimg.decode(...)` (или используйте `llmimg.get_prompt()`).

## Документация и разработка

- [docs/FORMAT_SPEC.md](docs/FORMAT_SPEC.md) — спецификация формата 1.1 (EBNF,
  семантика, стоимость токенов).
- [docs/TECH_SPEC_RU.md](docs/TECH_SPEC_RU.md) — техническое описание.
- [docs/CLI.md](docs/CLI.md), [docs/MCP.md](docs/MCP.md),
  [web/README.md](web/README.md), [docs/PUBLISHING.md](docs/PUBLISHING.md).
- [CHANGELOG.md](CHANGELOG.md), [docs/IDEAS.md](docs/IDEAS.md).

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -e .
python examples/demo.py
python -m pytest tests
```

## Лицензия

MIT.
