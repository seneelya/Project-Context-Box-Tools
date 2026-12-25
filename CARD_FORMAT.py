"""Контракт формата карточки — ЕДИНЫЙ источник истины.

Правь ФОРМАТ здесь; `validate_cards.py` / `graph_from_cards.py` / `collect_card_bundle.py` / `make_interface_card.py`
импортят эти переменные — код тулов не трогаем.

СКЕЛЕТ КАРТОЧКИ (точная форма с вложенностью; ЛЛМ дописывает прозу, прочитав исходник):

    # <name.ext>                    H1: ТОЛЬКО имя файла (== имени исходника)

    <one-line summary>             сводка: ПЕРВАЯ НЕПУСТАЯ строка после H1
                                   (пустая строка после заголовка — ок, так пишет ЛЛМ)
    Why for importers: <one line>  НЕОБЯЗАТЕЛЬНАЯ строка сразу под сводкой (1.6.0, Plan14):
                                   роль модуля, одна для ВСЕХ импортёров (базовые типы).
                                   Проза; штамп копирует её в Why импортёров как `(auto) …`.
                                   Сводкой не считается (FOR_IMPORTERS, for_importers_text()).

    ## <H2_SECTION>                каждый  ##  = элемент H2_SECTIONS (все, по порядку);
                                   у пакета (__init__) — H2_SECTIONS_PACKAGE.
    <body>                         если секция пуста — строка EMPTY  ((none))

    ### <H3_SUBSECTION>            только в Public API: группировка = H3_API_SUBSECTIONS
    #### `signature | name`        H4: одна запись-символ
    consumers N:                   строка ФАКТА (машинная: кто реально импортит символ;
                                   больше 8 — ОДНА строка `consumers N (by folder): …`);
    - a.py                        ПО ОДНОМУ потребителю на строку (Plan02 pt.1) — два
    - b.py                        независимых добавления правят РАЗНЫЕ строки, не одну
                                   и ту же (git-мердж сходится сам, не гарантированный
                                   конфликт).
    <|fill7|>                      ДИРЕКТИВА (ЛЛМ: описание или удалить). Номер уникален
                                   в карточке -> маркер адресуем целиком (`|>` закрывает,
                                   `fill7` не префикс `fill70`). ЧТО писать — по месту
                                   (секция/строка), а не по тексту маркера: правила —
                                   Guide__MakeCard.md Step 3, шапка FILL_HEADER над H1
                                   на него ссылается. См. number_directives().

    Тот же приём («одно значение — одна строка», Plan02 pt.1+2) — в `Package layout`
    (`known submodules (re-exported from):` + `- modname` построчно) и в `In-Project
    Dependencies` (переименована из `Dependencies Internal`, Plan03 pt.0 — старое
    "Internal" читалось как «внутри файла», не «внутри проекта»; таблица `Import |
    File Path | Symbols | Kind` — ОДНА СТРОКА НА СИМВОЛ, не на файл; факт без прозы).
    Проза `Why` вынесена из таблицы в отдельный bullet-список НИЖЕ неё, по одному
    импорту на строку — `Why` больше не смешана с фактом в одной физической строке,
    LLM правит только свою строку, не переписывая факты (Plan02 pt.3):

        ## In-Project Dependencies

        | Import | File Path | Symbols | Kind |
        |---|---|---|---|
        | `utils` | `utils.py` | `bar` | normal |
        | `utils` | `utils.py` | `baz` | normal |

        ### Why these imports are used (one line per import — free text)
        - `utils` — <прозу пишет LLM>
        - `ggml/src/ggml-cuda/*` (64: acc, add-id, …) — <одна строка на группу>

        Свёртка Why: ≥5 импортов БЕЗ прозы из одной папки -> одна строка-группа `папка/*`
        (N: имена) с ключом `папка/*`; импорт с написанной прозой всегда своей строкой.

    ## Runtime seams                ОПЦИОНАЛЬНАЯ секция (Plan03/Vision07, как
                                   `## Salvage` — появляется, только если есть что
                                   описывать; штамп не создаёт её пустой и не трогает
                                   существующую, кроме строки-контракта):

        ## Runtime seams

        Contract: `python __HQ/tools/make_interface_card.py --help-seams` (columns, Kind/Shape vocab, examples).

        | Target | Symbol | Kind | Shape | Why |
        |---|---|---|---|---|
        | `promo_engine.py` | `apply_discount` | by-path | dependent | loaded by feature flag |
        | `src/safety_screen.cpp` | `screen_core<float>` | twin | equal | CPU twin of main |

    ## Other                       ОПЦИОНАЛЬНАЯ (REQ-021 п.4): свободный текст агента для
                                   всего, чему нет места выше; штамп не создаёт, при
                                   перештамповке переезжает как есть.

    <!-- card-format: X.Y.Z -->    ПОСЛЕДНЯЯ строка файла (см. VERSION ниже) — какой
                                   версией контракта проштампована ЭТА карточка.
                                   Инвизибл в markdown-превью. Последняя строка, а не
                                   сразу после H1, чтобы не путаться с summary/прозой
                                   секций — парсер вычищает её из тела ДО разбора на
                                   секции (см. is_version_comment()), так что её
                                   позиция в файле — вопрос читаемости, не разбора.

Привязка «заголовок ↔ переменная» прямая:  `##` → H2_SECTIONS ,  `###` → H3_API_SUBSECTIONS .

ЕДИНЫЙ маркер обращения к агенту — `<|fillN|>` (строй через agent(), детектируй через
is_agent_directive() / has_agent_directive()). Выбран так, чтобы НЕ встречаться в коде (в py/cs/ts
`<|` — не синтаксис) и в markdown (тег не может начинаться с `|`, рендерится как есть). Незаполненная
директива в карточке = статус «ждёт прохода агента» (валидатор сообщает это, но НЕ как ошибку).
Детекторы терпят старые формы `<|Agent:NN … |>` и `<Agent: …>` — карточки в работе не ломаются,
перештамп переводит их в `<|fillN|>` (REQ-018).

ШАПКА `<!-- Fill each … -->` (FILL_HEADER) — ПЕРВАЯ строка карточки, НАД H1, всегда (и у
заполненной — иначе мигает в git): ссылка на гайд, где расписано, что писать в каждом месте. Все читатели ищут H1 как
первую строку `# ` и всё выше пропускают, поэтому сводка «первая непустая после H1» цела.
"""

import re

# H1 = ТОЛЬКО имя файла. Сводка = ПЕРВАЯ НЕПУСТАЯ строка после H1 (пустые строки после
# заголовков допустимы — контракт подогнан под ЛЛМ-паттерн «пустая строка после ## »).

# "Why for importers:" (1.6.0, Plan14) — OPTIONAL one line right under the summary, only for a
# module whose role is the same for every importer (base types: `vec3.h`). Prose of a person/agent,
# kept on re-stamp; the stamp copies its text into each importer's Why line as `(auto) <text>`.
# It is never the summary: every "first non-empty line after H1" reader skips it.
FOR_IMPORTERS = "Why for importers:"


def for_importers_text(line):
    """`Why for importers: X` -> 'X' ('' when the value is empty); any other line -> None."""
    s = line.strip()
    if not s.startswith(FOR_IMPORTERS):
        return None
    return s[len(FOR_IMPORTERS):].strip()


# A Why line (In-Project Dependencies) that starts with AUTO_MARK is the stamp's own: rewritten on
# every stamp; an agent who rewrites it drops the mark and the line becomes prose, kept.
# Sources: the own header (`x.cpp` -> `x.h`) and a dep's FOR_IMPORTERS field (`(auto) <field>`).
AUTO_MARK = "(auto)"
OWN_PAIR_WHY = f"{AUTO_MARK} its own header: the declarations this file implements."


def for_importers_of(card_text):
    """The field's value in a whole card (before the first `## `), or None: no line, an empty
    value, or a directive — nothing an importer could be given."""
    for ln in card_text.splitlines():
        if ln.strip().startswith("## "):
            break
        v = for_importers_text(ln)
        if v is not None:
            return v if v and not has_agent_directive(v) else None
    return None

# Обязательные  ## (H2)  для МОДУЛЬНОЙ карточки, в этом порядке. Секция не обнаружена -> тело EMPTY.
# "Dependencies Internal/External" переименованы в "In-Project/External Dependencies" (Plan03
# pt.0) — старое "Internal" читалось как "внутри файла", а не "внутри проекта". Старые заголовки
# остаются читаемыми через ALIASES (canon()), карточки со старым именем не ломаются при чтении.
H2_SECTIONS = [
    "Public API",
    "In-Project Dependencies",
    "External Dependencies",
    "How it works",
    "Doc links",
    "Discrepancies",
]
# ПАКЕТНАЯ/УЗЛОВАЯ карточка (__init__ и языковые индексы пакета) добавляет "Package layout"
# (подмодули со ссылками на их карточки); Public API там = диспетчеры + Re-exports.
H2_SECTIONS_PACKAGE = ["Package layout"] + H2_SECTIONS

# Файлы-«индексы пакета» (фасады): по ним карточка считается ПАКЕТНОЙ (Package layout +
# импорты трактуются как Re-exports). У каждого языка свой: Python __init__.py, TS/JS barrel
# index.*, Rust mod.rs.
PACKAGE_BASENAMES = ["__init__.py", "index.ts", "index.js", "index.tsx", "index.jsx", "mod.rs"]

# Рекомендуемые  ### (H3)  под Public API — НЕ закрытый список: группируй экспорт по виду
# и добавляй уместные для языка (Enums, Interfaces, Macros, ...). Порядок — важное первым.
H3_API_SUBSECTIONS = ["Functions", "Classes", "Constants", "Types", "Objects",
                      "Re-exports", "Consumed internals"]

# Ре-экспорты/алиасы: имена, выставленные наружу, но живущие в другом файле (напр.
# back-compat `_setup = register_cli`). Здесь `_`-имена ДОПУСТИМЫ — это намеренный
# интерфейс, поэтому validator НЕ считает их "private in Public API".
REEXPORT_SUBSECTION = "Re-exports"

# "Consumed internals": `_`-приватные имена, которые ФАКТИЧЕСКИ импортируются другими
# файлами (обратный индекс) — де-факто интерфейс, хотя названы приватно. Здесь `_`-имена
# тоже ДОПУСТИМЫ. Заполняется штемпелем `make_interface_card.py` из consumed surface.
CONSUMED_SUBSECTION = "Consumed internals"

# Подсекции Public API, где приватные `_`-имена легальны (не флагаются валидатором).
PRIVATE_OK_SUBSECTIONS = {REEXPORT_SUBSECTION, CONSUMED_SUBSECTION}

# Таблица "Dependencies Internal" — колонки в фиксированном порядке. `Why` больше не
# колонка (Plan02 pt.3) — вынесена в отдельный bullet-список "### Why these imports are
# used" под таблицей, факт и проза больше не в одной физической строке.
DEPS_COLUMNS = ["Import", "File Path", "Symbols", "Kind"]
EDGE_COLUMN = "File Path"     # из какой колонки берём рёбра графа (root-relative путь к файлу)
IMPORT_KINDS = ["normal", "lazy", "conditional", "type"]

# Reference to a file of ANOTHER source root (1.7.0, REQ-025; roots = CONFIG__TOOLS.PROJECT_ROOTS):
# `<root>:<path from that root>`, e.g. `blender:source/blender/python/intern/bpy_rna.cc`. Allowed
# wherever a card names a project file: the File Path column, a Runtime seams Target, a `pair:`
# fact. Inside one root a path stays bare, as before (the stamp never writes a prefix: a link
# across roots — Python -> C++ `bpy` — is a runtime seam the agent writes by hand). The prefix
# counts only when it is a configured root name (>= 2 characters), so `http://x`, `C:\x` or
# `std::x` stay plain text. Cards of a non-default root R live in `<MAP_DIR>/R/`; in the graph
# their ids are `R:<path>` too. Parsing: `project_roots.Roots.split`.
ROOT_REF_SEP = ":"
# `conditional` may carry its condition: `conditional(GGML_USE_CUDA)` (C/C++ `#if` around the
# include, Plan08). A `|` inside the cell is written `\|` (GitHub-markdown) — `A \|\| B`.

# "## Build facts" — ОПЦИОНАЛЬНАЯ H2-секция ФАКТОВ (Plan08, C/C++): пара header<->impl, `#if`-зоны,
# кто включает файл во ВСЁМ дереве, подсказки швов, непрозрачные зоны. Пишется модулем языка
# (`stamp_langs/<lang>.fact_sections`), штамп перезаписывает её целиком на каждом проходе —
# прозу сюда не писать (её место — How it works / Runtime seams). Номеров строк здесь НЕТ: якоря —
# имена (функция/таблица, где стоит зона/шов), иначе любая правка выше сдвигает номера и
# перештамповка переписывает карточку (git-шум); найти по имени — `get_codeblock --name`.
BUILD_FACTS_SECTION = "Build facts"

# "API: in source" (1.3.0, Vision10 §3 / Plan09 step 3). Where the source file IS the interface
# (a C/C++ header), the card does NOT copy its signatures — the author's file has them, with
# the author's comments. Public API then holds, instead of H3/H4 entries:
#
#     API: in source — `get_codeblock --file ggml/include/ggml-backend.h --outline` (143 declarations)
#
#     | Family | Decls | From | Used from (by folder) |       FACT, rebuilt every stamp: API
#     |---|---|---|---|                                     families (author's sections -> name
#     | Backend scheduler | 21 | `ggml_backend_sched_new` | 12: src 5, … |  prefix -> kind)
#
#     ### What each family is for (one line per family — free text)
#     - `Backend scheduler` — <|fill7|>                    PROSE, keyed by family name; survives
#                                                           re-stamps; a vanished family -> Salvage
#
# The marker line makes such a Public API valid without H4 entries; the named source must exist.
API_IN_SOURCE = "API: in source"
# `From` = the family's first declaration — a NAME, not a line range: a line range shifts on
# every edit above it (git noise on every restamp); the name stays, and
# `get_codeblock --file H --name <From>` lands on it.
FAMILIES_COLUMNS = ["Family", "Decls", "From", "Used from (by folder)"]
FAMILY_WHY_SUBSECTION = "What each family is for"
_API_IN_SOURCE_RE = re.compile(r"^API: in source — `get_codeblock --file (\S+) --outline`")


def api_in_source_line(file_rel, n_decls):
    return f"{API_IN_SOURCE} — `get_codeblock --file {file_rel} --outline` ({n_decls} declarations)"


def api_in_source_file(line):
    """The source a marker line points at, or None when the line is not the marker."""
    m = _API_IN_SOURCE_RE.match(line.strip())
    return m.group(1) if m else None

# "## Runtime seams" — ОПЦИОНАЛЬНАЯ H2-секция (Plan03/Vision07): связи, которых не видно из
# импортов (динамическая загрузка по пути, отдельный процесс, общий файл, шина событий). НЕ
# входит в H2_SECTIONS/H2_SECTIONS_PACKAGE — как "## Salvage", появляется только если есть что
# описывать, штамп никогда не создаёт её пустой. Таблица `SEAM_COLUMNS` пишется целиком ЛЛМ
# (штамп её не трогает, кроме строки-контракта — см. make_interface_card.py); Kind/Shape — два
# НЕЗАВИСИМЫХ закрытых словаря, любая комбинация валидна.
RUNTIME_SEAMS_SECTION = "Runtime seams"

# "## Other" — ОПЦИОНАЛЬНАЯ H2-секция (REQ-021 п.4): свободный текст агента для всего, чему нет
# места в других секциях. Штамп её не создаёт и директиву туда не ставит; при перештамповке она
# переезжает как есть (абзацы сохраняются), после Runtime seams, перед Salvage.
OTHER_SECTION = "Other"
SEAM_COLUMNS = ["Target", "Symbol", "Kind", "Shape", "Why"]

# Kind (канал): по какому механизму существует связь. file/event неоднозначны по направлению
# без явной пометки — допускают суффикс через ":". by-path/process/http однозначны конвенцией
# "строку пишет инициатор/загрузчик", суффикс для них не предусмотрен.
# twin (REQ-021 p.4): the same logic written twice (a CPU function and its GLSL shader) — no call
# between them, but they must change together; symmetric, so no direction suffix.
SEAM_KIND_BASE = ["by-path", "process", "http", "file", "event", "vtable", "registry", "twin"]
SEAM_KIND_SUFFIXES = {
    "file": ["reads", "writes", "reads+writes"],
    "event": ["emits", "listens"],
}

# Shape (форма связи): ломается ли что-то, если цель исчезнет — у зависимой стороны (dependent),
# у обеих (equal) или ни у кого (reference, чисто справочная связь).
SEAM_SHAPE = ["dependent", "equal", "reference"]


def is_valid_seam_kind(s):
    """True, если `s` — валидное значение Kind, с учётом суффиксов направления у file/event."""
    s = s.strip()
    if s in SEAM_KIND_BASE:
        return s not in SEAM_KIND_SUFFIXES  # file/event без суффикса недопустимы — направление обязательно
    if ":" in s:
        base, _, suffix = s.partition(":")
        return base in SEAM_KIND_SUFFIXES and suffix in SEAM_KIND_SUFFIXES[base]
    return False


def is_valid_seam_shape(s):
    """True, если `s` — одно из трёх значений Shape."""
    return s.strip() in SEAM_SHAPE


# Строка-контракт над таблицей Runtime seams — ФАКТ, не проза (Vision07): штамп пишет и
# перезаписывает её на КАЖДОМ проходе, как строку версии (см. version_comment() выше), агент её
# не редактирует и не удаляет. Узнаётся по фиксированному префиксу "Contract:" (Plan03 pt.2).
_SEAM_CONTRACT_TEXT = ("Contract: `python __HQ/tools/make_interface_card.py --help-seams` "
                       "(columns, Kind/Shape vocab, examples).")


def seam_contract_line():
    """Render the Runtime seams contract-note line (always current, refreshed every stamp)."""
    return _SEAM_CONTRACT_TEXT


def is_seam_contract_line(line):
    """True, если `line` — строка-контракт Runtime seams (по префиксу, не по точному тексту —
    переживает будущую правку формулировки)."""
    return line.strip().startswith("Contract:")

# Маркер пустой секции/ячейки. Парсер принимает и вариант в бэктиках: `(none)`.
EMPTY = "(none)"

# ЕДИНЫЙ маркер директивы агенту: `<|fillN|>`. Строй только через agent(); детектируй
# через is_agent_directive() (поле ЦЕЛИКОМ = директива) / has_agent_directive() (есть где-либо).
# Bump on any change that affects the card's ON-DISK FORMAT (section names, table
# columns, list-vs-single-line facts, directive marker) — cards have real external
# readers (Hermes agents), so this is a public contract, not a private detail. Stamped
# into every card as its LAST line (see version_comment()/is_version_comment() below) so
# an already-written card carries its own provenance — a version number that only lives
# in this file tells you nothing about files stamped by an older copy of the tool.
# 1.4.0 (REQ-018): directive `<|fillN|>` + one FILL_HEADER above the H1 (was a full sentence
# per slot, `<|Agent:NN … |>`).
# 1.5.0 (REQ-021 p.4): Runtime seams Kind `twin`; optional free-text `## Other`, kept on re-stamp.
# 1.6.0 (Plan14): optional `Why for importers:` line under the summary; importers' Why `(auto)`.
# 1.7.0 (REQ-025): `<root>:<path>` — a reference to a file of another source root (ROOT_REF_SEP).
VERSION = "1.7.0"

_VERSION_RE = re.compile(r"^<!--\s*card-format:\s*(\S+)\s*-->\s*$")


def version_comment(version=None):
    """Render the card-format version marker line (belongs LAST in the file)."""
    return f"<!-- card-format: {version or VERSION} -->"


def is_version_comment(line):
    """True if `line` is a card-format version marker (any version, so old stamps
    from a future/past VERSION are still recognized and stripped correctly)."""
    return bool(_VERSION_RE.match(line.strip()))


# Маркер `<|fillN|>` (REQ-018). Раньше в КАЖДОМ слоте стояла фраза-инструкция
# (`<|Agent:07 describe the actual mechanism … |>`, до 150 знаков): агент читал её сотни раз
# и цитировал целиком в old_string каждой правки. Теперь что писать — по МЕСТУ слота, правила
# в Guide__MakeCard.md Step 3 (FILL_HEADER ссылается). Замер (Qwen3.6/Gemma-4): `<|fill5|>` = 4 токена; цифры режутся по
# одной, поэтому номер без ведущего нуля. Голые `{{5}}`/`[[5]]` короче, но встречаются в коде
# (C++ brace-init, f-строки, Jinja, `[[nodiscard]]`) — детекторы спутали бы их с фактами.
AGENT_OPEN = "<|fill"
AGENT_CLOSE = "|>"
# Старые формы — только для чтения карточек в работе; перештамп переводит их в новую.
_LEGACY_OPENS = ("<|Agent:", "<Agent:")
# Порядок важен: сначала точные формы, легаси `<Agent:…>` — последней (у неё нет `|`).
_AGENT_RE = re.compile(r"<\|fill\d*\|>|<\|Agent:.*?\|>|<Agent:.*?>", re.S)


def agent():
    """Директива агенту: '<|fill|>'; номер ставит number_directives() над готовой карточкой."""
    return f"{AGENT_OPEN}{AGENT_CLOSE}"


def is_agent_directive(text):
    """True, если (stripped) поле ЦЕЛИКОМ = незаполненная директива-плейсхолдер (любая форма)."""
    s = text.strip().strip("`").strip()
    return bool(re.match(r"<\|fill\d*\|>", s)) or s.startswith(_LEGACY_OPENS)


def has_agent_directive(text):
    """True, если ГДЕ-ЛИБО в тексте осталась незаполненная директива агенту (любая форма)."""
    return bool(_AGENT_RE.search(text))


# Нумерация директив. Маркеры в карточке одинаковы, поэтому АДРЕСОВАТЬ конкретный без номера
# нельзя: правка «замени вот этот» не выражается через уникальный old_string. Закрывающая `|>`
# делает маркер уникальным целиком: `<|fill1|>` не префикс `<|fill10|>`.
#
# Номер ПОЗИЦИОННЫЙ, не стабильный: добавили функцию — последующие сдвинулись.
# Осознанно: стабильность нужна только сценарию «отштамповали → заполнили часть →
# перештамповали», он редкий; зато нумерация не зависит от имён и языка и не может
# разойтись с фактическим содержимым карточки.
def number_directives(text, start=1):
    """Перенумеровать все директивы в тексте карточки: `<|fill7|>`.

    Идемпотентна: уже стоящий номер СНИМАЕТСЯ и ставится заново (merge протаскивает
    незаполненные директивы из старой карточки вместе с их прежними номерами). Старые формы
    (`<|Agent:07 … |>`, `<Agent: …>`) переписываются в `<|fillN|>` (REQ-018): их текст больше
    не нужен — что писать, говорит место (Guide__MakeCard.md Step 3).
    """
    counter = [start - 1]

    def _repl(m):
        counter[0] += 1
        return f"{AGENT_OPEN}{counter[0]}{AGENT_CLOSE}"

    return _AGENT_RE.sub(_repl, text)


# Шапка над H1 — одна строка-ссылка: что писать в каждом месте, расписано в Guide__MakeCard.md
# Step 3 (исполнитель читает гайд раз на пачку). Полный список прямо в шапке стоил ~156 токенов
# на карточку — больше, чем экономят короткие маркеры (замер на sim, REQ-018).
# В тексте шапки нет `<|fill` с цифрой, поэтому детекторы её директивой не считают.
FILL_HEADER = "<!-- Fill each <|fillN|> by its place: __HQ/guides/Guide__MakeCard.md Step 3 -->"


def is_fill_header(line):
    """True, если строка — шапка FILL_HEADER (по префиксу: переживает правку формулировки)."""
    return line.strip().startswith("<!-- Fill each ")


# Синонимы старых/иноязычных токенов -> канон (для миграции и терпимого чтения).
ALIASES = {
    # секции
    "Публичный API": "Public API",
    "Dependencies Internal": "In-Project Dependencies",
    "Зависимости (внутренние)": "In-Project Dependencies",
    "Internal dependencies": "In-Project Dependencies",
    "Dependencies External": "External Dependencies",
    "Внешние зависимости": "External Dependencies",
    "External dependencies": "External Dependencies",
    "Принцип работы": "How it works",
    "Расхождения docstring ↔ код": "Discrepancies",
    "Docstring ↔ code discrepancies": "Discrepancies",
    "Раскладка пакета": "Package layout",
    "Публичный API (реэкспорт из пакета)": "Public API",
    # подсекции
    "Функции": "Functions",
    "Классы": "Classes",
    # колонки
    "Импортирует": "Import",
    "Из файла": "File Path",
    "From file": "File Path",
    "Объекты": "Symbols",
    "Objects": "Symbols",
    "Зачем": "Why",
    "Как": "Kind",
}


def canon(token):
    """Канонизирует заголовок/колонку через ALIASES (иначе возвращает как есть)."""
    return ALIASES.get(token.strip(), token.strip())


def is_empty(text):
    """True, если тело секции/ячейка — маркер пустоты (с бэктиками или без).

    Терпимо к пояснению после маркера на ТОЙ ЖЕ строке: `(none) — почему`
    (естественный инстинкт LLM — аннотировать; формат адаптируется к нему).
    Многострочное тело со структурой ниже (H3/таблица) пустым НЕ считается —
    иначе реальные подсекции молча потерялись бы. Защита от `(nonexistent)` и т.п.:
    сразу за маркером должен идти не буквенно-цифровой символ (пробел, тире, пунктуация).
    """
    s = text.strip().strip("`").strip()
    if s == EMPTY:
        return True
    lines = [ln for ln in s.splitlines() if ln.strip()]
    if len(lines) != 1:
        return False
    first = lines[0].strip().strip("`").strip()
    if first == EMPTY:
        return True
    tail = first[len(EMPTY):]
    return first.startswith(EMPTY) and not tail.lstrip()[:1].isalnum()


def is_package(filename):
    """True для пакетной/узловой карточки (__init__ и языковые аналоги)."""
    return filename.rsplit("/", 1)[-1] in PACKAGE_BASENAMES


def sections_for(filename):
    """Обязательные секции для карточки данного файла (пакет vs модуль)."""
    return H2_SECTIONS_PACKAGE if is_package(filename) else H2_SECTIONS


if __name__ == "__main__":
    # Not a CLI — it's the format contract. Running it (or --help) prints the
    # skeleton (this module's docstring) so you can read the contract directly.
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    print(__doc__)
