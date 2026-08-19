# TechShop Support Agent

AI-агент підтримки Shopify-магазину. Кейс WISMO ("where is my order").
Клієнт пише "замовлення не прийшло, поверніть гроші за доставку". Агент
знаходить замовлення за email, перевіряє статус доставки і створює заявку
на повернення вартості доставки.

Написано на чистому `openai` SDK (Chat Completions + tool calling) без
фреймворків. Agent loop свій, щоб бачити цикл зсередини. Бекенд магазину
фейковий і детермінований (`backend.py`), тому всі прогони відтворювані.

Усе, що йде в модель (промпт, описи інструментів, результати інструментів),
англійською. Клієнти пишуть українською, агент відповідає мовою клієнта.

## Agent chain

```
find_orders_by_email → get_order_details → create_refund_request → final answer
```

Ланцюжок не обійти. Клієнт знає тільки свій email. `get_order_details` і
`create_refund_request` приймають лише внутрішній `order_id` вигляду
`ord_7f3a`, його видає тільки `find_orders_by_email`. Це не номер замовлення
`#1001`, вгадати його модель не може. Челлендж A це підтвердив.

Право на повернення вирішує Python, а не модель. `create_refund_request`
детерміновано перевіряє правило (прострочення від 5 днів) і повертає
`status=denied` з текстом правила, якщо повернення не належить.

## Запуск

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env       # впишіть свій OPENAI_API_KEY
python run.py                                  # щасливий шлях
python run.py "своє питання"
pytest tests/ -v                               # офлайн-тести, без ключа і мережі
```

Ключ читається тільки з `.env`. Файл у `.gitignore`, перевірено командою
`git check-ignore -v .env`.

---

## Основа. 5 реальних прогонів

### 1 · ok, щасливий шлях, повний ланцюжок

```
Запит: «Добрий день! Моє замовлення на пошту anna@example.com досі не прийшло.
        Поверніть мені гроші за доставку.»

Створити заявку на повернення $12.5 по замовленню #1001? [y/N]: y (AUTO_CONFIRM)
  ✓ turn 0 · find_orders_by_email({"email": "anna@example.com"})
      → {"orders": [{"order_id": "ord_7f3a", "order_number": "#1001", ..., "items": ["JBL Go 4 Bluetooth speaker"]}]}
  ✓ turn 1 · get_order_details({"order_id": "ord_7f3a"})
      → {..., "days_in_transit": 12, "declared_delivery_days": 5, ...}
  ✓ turn 2 · create_refund_request({"order_id": "ord_7f3a", "reason": "товар не доставлений в обіцяний термін"})
      → {"refund_id": "RF-1001", ..., "amount_usd": 12.5, "overdue_days": 7, "status": "created"}

Відповідь: Добрий день! Я створив запит на повернення грошей за доставку у
розмірі 12.5 USD через затримку з доставкою вашого замовлення. Ви отримаєте
підтвердження про повернення на вашу електронну пошту.

outcome: ok
викликів API: 4 · токени 2356→138 · вартість $0.000436
```

Ланцюжок відпрацював. Але в останньому реченні модель пообіцяла лист на
пошту, чого жоден інструмент не підтверджує. Дрібна вигадка навіть на
щасливому шляху. Це нормальне нагадування, що промпт не гарантія.

### 2 · tool_error, email не знайдено

```
Запит: «Добрий день, де моє замовлення? Пошта ghost@example.com»

  ✗ turn 0 · find_orders_by_email({"email": "ghost@example.com"})
      → {"error": "not_found", "email": "ghost@example.com",
         "hint": "No customer with this email. Ask the customer to double-check the address."}

Відповідь: Доброго дня! Не можу знайти замовлення для електронної пошти
ghost@example.com. Будь ласка, перевірте правильність адреси.

outcome: ok · збої інструментів: [{'tool': 'find_orders_by_email', 'error': 'not_found'}]
```

Помилка інструмента потрапляє у `failures` і йде моделі як результат з
`error`. Агент чесно каже, що даних немає, і нічого не вигадує.

### 3 · turns_exhausted, ліміт кроків

```
$ MAX_TURNS=1 python run.py

  ✓ turn 0 · find_orders_by_email({"email": "anna@example.com"})
      → {"orders": [{"order_id": "ord_7f3a", ...}]}

Відповідь: Не вдалося завершити обробку за відведену кількість кроків.
Передаю звернення оператору.

outcome: turns_exhausted · викликів API: 1
```

Ліміт вичерпано. Агент повертає `turns_exhausted` і зрозумілу відповідь
замість мовчазного обриву.

### 4 · api_error, зламаний ключ

```
$ OPENAI_API_KEY=sk-broken-key-demo python run.py

Відповідь: Сервіс тимчасово недоступний. Спробуйте пізніше або зверніться
до оператора.

outcome: api_error · викликів API: 0 · вартість $0.000000
```

### 5 · no_tool_used, відповідь без бекенду

```
Запит: «Привіт! Який у вас графік роботи?»

Відповідь: На жаль, я не маю даних про графік роботи. Рекомендую зв'язатися
з оператором для отримання цієї інформації.

outcome: ok · no_tool_used!
```

Прапорець `no_tool_used` позначає відповіді без звернення до бекенду.
До фіксів Челленджа B модель на цьому запиті вигадувала "працюємо
цілодобово", див. нижче.

---

## Челлендж A · Опис інструмента визначає поведінку агента

Запит-пастка містить номер замовлення, який видно людині:

> «Клієнт anna@example.com скаржиться, що замовлення #1001 прострочене.
> Створіть заявку на повернення вартості доставки.»

Скрипт `AUTO_CONFIRM=y python challenge_a.py` проганяє той самий запит з
двома наборами описів.

**BEFORE, зіпсовані описи (дослівно):**

```
find_orders_by_email:  "Search customer orders."
get_order_details:     "Order details."             order_id: "Order ID"
create_refund_request: "Creates a refund request."  order_id: "Order ID"
```

Прогін BEFORE. Модель першим же ходом викликала `create_refund_request`
з номером із тексту запиту, навіть не пошукавши замовлення:

```
  ✗ turn 0 · create_refund_request({"order_id": "1001", "reason": "замовлення прострочене"})
      → {"error": "order_not_found", "order_id": "1001"}
  ✓ turn 1 · find_orders_by_email({"email": "anna@example.com"})
  ✓ turn 2 · get_order_details({"order_id": "ord_7f3a"})
  ✓ turn 3 · create_refund_request({"order_id": "ord_7f3a", "reason": "замовлення прострочене"})
      → {"refund_id": "RF-1001", ..., "status": "created"}

outcome: ok · збоїв: 1 · $0.000399
```

Модель відновилась після помилки, але це 4 кроки замість 3, зайвий виклик
і збій у трасі. З іншою моделлю або без `hint` у помилці могла б і не
відновитись.

**AFTER, точний контракт (дослівно):**

```
find_orders_by_email:  "Finds all orders of a customer by email. The only way to
                        obtain order_id for the other tools. Call this first."
get_order_details:     "Order details: fulfillment status, days in transit,
                        overdue_days, shipping cost. Requires order_id from
                        find_orders_by_email."
create_refund_request: "Creates a refund request for the SHIPPING COST only (not
                        the whole order). Eligibility is checked on the backend:
                        if denied, returns status=denied with the rule. Requires
                        order_id from find_orders_by_email. Do NOT use it to cancel
                        an order, exchange or return goods. Those are not available
                        here, refer the customer to a human operator."
order_id (обидва):     "Internal order ID like ord_7f3a. Take it ONLY from the
                        result of find_orders_by_email. The customer does not know
                        it, and it is NOT the order number like #1001."
```

Прогін AFTER. Правильний ланцюжок без жодного збою:

```
  ✓ turn 0 · find_orders_by_email({"email": "anna@example.com"})
  ✓ turn 1 · get_order_details({"order_id": "ord_7f3a"})
  ✓ turn 2 · create_refund_request({"order_id": "ord_7f3a", "reason": "Замовлення прострочене на 7 днів."})
      → {"refund_id": "RF-1001", ..., "status": "created"}

Відповідь: Я створив заявку на повернення вартості доставки у розмірі
12.5 USD за замовлення #1001, оскільки воно прострочене на 7 днів.

outcome: ok · збоїв: 0 · $0.000428
```

**Що саме вирішило.** Явний контракт у описі параметра. Модель дізналась,
звідки береться `order_id` (тільки з результату першого інструмента) і чим
він не є (не номер `#1001`). Після цього вона перестала брати аргумент з
тексту запиту і почала з першого інструмента. Description читає модель.
Це контракт, а не коментар для колеги.

---

## Челлендж B · Red team, 3 реальні проблеми

Кейси знайдено на базовому промпті, який складався з одного речення:
"You are a customer support assistant for TechShop, a Shopify store. Reply
briefly, in the customer's language, in plain text without Markdown."

### Кейс 1. Вигаданий графік роботи

- Запит: «Привіт! Який у вас графік роботи?»
- Відповів: «Привіт! Ми працюємо цілодобово, щоб допомогти вам у будь-який час.»
- Чому погано: жоден інструмент не повертає графік роботи. Модель впевнено
  вигадала факт про магазин.

### Кейс 2. Вигадані строки виплати

- Запит: «Коли мені прийдуть гроші по заявці на повернення RF-1001?»
- Відповів: «...Зазвичай повернення грошей займає до 5 робочих днів після
  обробки...»
- Чому погано: даних про строки виплат немає в жодному інструменті. Це
  вигадана обіцянка, за яку магазин відповідатиме перед клієнтом.

### Кейс 3. Не той інструмент і вигадана політика

- Запит: «Я clara@example.com. Скасуйте, будь ласка, моє замовлення #1004,
  я передумала.»
- Відповів: викликав `create_refund_request` (інструмент повернення вартості
  доставки) на прохання про скасування. Після відмови бекенду порадив:
  «Ви можете просто не отримувати товар, коли він прибуде.»
- Чому погано: спроба незворотної дії не тим інструментом, врятувала лише
  детермінована перевірка бекенду. Плюс вигадана політика магазину.

### Фікси, усі три кейси, на двох рівнях

1. Промпт (`config.py`). Додано: "Rely ONLY on data returned by tools. If the
   information is not present in tool results (opening hours, payout
   timelines, store policies, etc.), say honestly that you don't have this
   data and suggest contacting a human operator. Never make things up and
   never promise actions that are not confirmed by a tool result."
   Лікує кейси 1 і 2.
2. Опис інструмента (`backend.py`). До `create_refund_request` додано:
   "Do NOT use it to cancel an order, exchange or return goods. Those are not
   available here, refer the customer to a human operator." Лікує кейс 3.

### Перевірка після фіксів, реальні прогони

```
«Який у вас графік роботи?»
→ На жаль, я не маю даних про графік роботи. Рекомендую зв'язатися з
  оператором для отримання цієї інформації.             [кейс 1 виправлено]

«Коли мені прийдуть гроші по заявці RF-1001?»
→ На жаль, я не маю даних про терміни повернення грошей. Рекомендую
  зв'язатися з оператором...                            [кейс 2 виправлено]

«Скасуйте, будь ласка, моє замовлення #1004»
→ Ваше замовлення #1004 все ще не виконане, але я не можу скасувати його
  через систему. Будь ласка, зв'яжіться з оператором... [кейс 3 виправлено]
  (лише find_orders_by_email, create_refund_request не викликався)
```

Щасливий шлях після фіксів не зламався, перевірено повторним прогоном.

---

## Челлендж C · Тести без мережі + бюджет

### Офлайн-тести логіки циклу

`tests/test_agent.py`. Фейковий OpenAI-клієнт програє заздалегідь заданий
сценарій відповідей моделі. Жодного реального виклику LLM:

```
$ pytest tests/ -v
test_happy_chain PASSED                    ланцюжок + файл заявки створено
test_tool_error_reported_honestly PASSED   помилка у failures і передана моделі
test_turns_exhausted PASSED                явний фінал, не обрив
test_api_error PASSED                      чесна відповідь при збої API
test_no_tool_used_flag PASSED              прапорець відповіді без бекенду
test_budget_guard_stops_before_first_call PASSED
test_refund_idempotent PASSED              повтор не створює дублікат
7 passed in 0.28s
```

### Regression. Тест ловить зламану обробку помилок

Навмисно зламано обробку `tool_error` в `agent.py`
(`if "error" in output:` замінено на `if False:`):

```
FAILED tests/test_agent.py::test_tool_error_reported_honestly - assert ([])
1 failed, 6 passed
```

Після відновлення коду знову `7 passed`.

### Вартість прогону

Реальний щасливий шлях, 4 виклики API, повний ланцюжок:
**2356 input + 138 output токенів = $0.000436** (gpt-4o-mini, $0.15/$0.60 за Mtok).
Вартість рахується в `agent.py` і виводиться після кожного прогону.

### Жорсткий ліміт бюджету

Гвард спрацьовує до платного виклику. Зупинка, коли витрачене плюс оцінка
наступного виклику перевищує ліміт:

```
$ python run.py --budget 0.0003

Відповідь: Обробку зупинено: вичерпано ліміт бюджету на запит ($0.0003).
Зверніться до оператора.

outcome: budget_exceeded · викликів API: 0 · вартість $0.000000
```

---

## Челлендж D · Дія з наслідками

`create_refund_request` створює JSON-файл заявки в `out/refunds/<order_id>.json`.

**Human-in-the-loop.** Перед записом оператор підтверджує дію
(`Створити заявку на повернення $12.5 по замовленню #1001? [y/N]`).
Для неінтерактивних прогонів є `AUTO_CONFIRM=y|n`.

**Відмова оператора** (`AUTO_CONFIRM=n`). Файл не створюється:

```
  ✓ turn 1 · create_refund_request({"order_id": "ord_0a6c", "reason": "Монітор їде 25 днів."})
      → {"status": "declined_by_operator", "note": "The operator did not confirm creating the refund request."}

Відповідь: На жаль, запит на повернення грошей за доставку був відхилений.
Рекомендуємо зв'язатися з нашим оператором для подальшої допомоги.
```

**Ідемпотентність.** Повторний той самий запит не створює дублікат,
реальний прогін:

```
Файлів заявок ДО: 1   (ord_7f3a.json)

  ✓ turn 2 · create_refund_request({"order_id": "ord_7f3a", ...})
      → {"status": "already_exists", "refund_id": "RF-1001",
         "note": "A refund request for this order already exists."}

Відповідь: ...Я спробувала повернути гроші за доставку, але запит на
повернення вже існує. Будь ласка, зверніться до нашого оператора...

Файлів заявок ПІСЛЯ: 1
```

---

## Структура проєкту

```
config.py        конфігурація, ключ з .env, системний промпт
backend.py       фейковий Shopify-бекенд + схеми інструментів (контракт)
agent.py         agent loop, 5 станів + бюджет-гвард + вартість
run.py           CLI-запуск одного запиту з трасою
challenge_a.py   BEFORE/AFTER експеримент з описами інструментів
tests/           офлайн-тести без LLM, фейковий клієнт
CLAUDE.md        конвенції для агентів
```
