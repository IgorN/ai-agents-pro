"""
Agent loop «міркуй → дій → спостерігай» на OpenAI Chat Completions.

Окрім щасливого шляху явно обробляються:
  tool_error       інструмент повернув помилку, видно у failures
  turns_exhausted  вичерпано MAX_TURNS, чесна відповідь замість обриву
  api_error        API недоступне після ретраїв
  no_tool_used     модель відповіла без бекенду, прапорець у результаті
  budget_exceeded  жорсткий ліміт бюджету, стоп до наступного платного виклику
"""

import json
import time
from config import API_KEY, MODEL, MAX_TOKENS, MAX_TURNS, BUDGET_USD, SYSTEM_PROMPT
from backend import dispatch, TOOLS

# ціни $/Mtok (input, output)
PRICES = {"gpt-4o-mini": (0.15, 0.60),
          "gpt-4o": (2.50, 10.00)}

# Консервативна оцінка вартості одного виклику, приблизно 1000 токенів входу.
# Потрібна, щоб бюджет-гвард зупиняв до платного виклику, а не після.
EST_CALL_COST_USD = 0.0005

USAGE = {"calls": 0, "in": 0, "out": 0}

_client = None


def _get_client():
    global _client
    if _client is None:
        if not API_KEY:
            raise SystemExit("Не знайдено OPENAI_API_KEY.\n"
                             "  cp .env.example .env  і впишіть ключ.")
        from openai import OpenAI
        _client = OpenAI(api_key=API_KEY)
    return _client


def reset_usage():
    USAGE.update({"calls": 0, "in": 0, "out": 0})


def cost_usd() -> float:
    p_in, p_out = PRICES.get(MODEL, (2.50, 10.00))
    return USAGE["in"] / 1e6 * p_in + USAGE["out"] / 1e6 * p_out


def _call(**kwargs):
    """Виклик API з ретраями на перевантаження і rate limit."""
    from openai import APIError, APIStatusError
    for attempt in range(3):
        try:
            resp = _get_client().chat.completions.create(**kwargs)
            USAGE["calls"] += 1
            USAGE["in"] += resp.usage.prompt_tokens
            USAGE["out"] += resp.usage.completion_tokens
            return resp
        except APIStatusError as e:
            if e.status_code in (429, 500, 503) and attempt < 2:
                time.sleep(2 ** attempt)
                continue
            raise
        except APIError:
            if attempt < 2:
                time.sleep(2 ** attempt)
                continue
            raise


def _result(answer, outcome, trace, failures, turns, started, **extra):
    return {"answer": answer, "outcome": outcome, "trace": trace,
            "failures": failures, "turns": turns,
            "no_tool_used": outcome == "ok" and not trace,
            "elapsed_sec": round(time.time() - started, 2),
            "usage": dict(USAGE), "cost_usd": round(cost_usd(), 6), **extra}


def run_agent(query: str, system: str = SYSTEM_PROMPT, tools: list = None,
              budget_usd: float = BUDGET_USD) -> dict:
    tools = TOOLS if tools is None else tools
    messages = [{"role": "system", "content": system},
                {"role": "user", "content": query}]
    trace, failures = [], []
    started = time.time()

    for turn in range(MAX_TURNS):
        # Бюджет перевіряється до платного виклику. Якщо витрачене плюс
        # оцінка наступного виклику перевищує ліміт, зупиняємось.
        if cost_usd() + EST_CALL_COST_USD > budget_usd:
            return _result(
                "Обробку зупинено: вичерпано ліміт бюджету на запит "
                f"(${budget_usd}). Зверніться до оператора.",
                "budget_exceeded", trace, failures, turn, started,
                budget_usd=budget_usd)

        try:
            resp = _call(model=MODEL, max_tokens=MAX_TOKENS,
                         messages=messages, tools=tools)
        except Exception as e:
            return _result(
                "Сервіс тимчасово недоступний. Спробуйте пізніше або "
                "зверніться до оператора.",
                "api_error", trace, failures, turn, started,
                error=f"{type(e).__name__}: {e}")

        msg = resp.choices[0].message

        if not msg.tool_calls:                        # фінальна відповідь
            return _result((msg.content or "").strip(), "ok",
                           trace, failures, turn + 1, started)

        messages.append({"role": "assistant", "content": msg.content,
                         "tool_calls": [
                             {"id": tc.id, "type": "function",
                              "function": {"name": tc.function.name,
                                           "arguments": tc.function.arguments}}
                             for tc in msg.tool_calls]})

        for tc in msg.tool_calls:
            try:
                args = json.loads(tc.function.arguments)
            except json.JSONDecodeError as e:
                args, output = {}, {"error": f"bad_json_args: {e}"}
            else:
                output = dispatch(tc.function.name, args)
            step = {"turn": turn, "tool": tc.function.name, "input": args,
                    "output": output}
            if "error" in output:
                step["failed"] = True
                failures.append({"tool": tc.function.name,
                                 "error": output["error"]})
            trace.append(step)
            messages.append({"role": "tool", "tool_call_id": tc.id,
                             "content": json.dumps(output, ensure_ascii=False)})

    return _result(
        "Не вдалося завершити обробку за відведену кількість кроків. "
        "Передаю звернення оператору.",
        "turns_exhausted", trace, failures, MAX_TURNS, started)
