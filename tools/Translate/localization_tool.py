#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Инструмент локализации Vanessa Automation.

Подкоманды:
  scan-messages   поиск локализуемых ключей в BSL и сверка с макетами Messages
  apply-messages  добавление/нормализация строк во всех макетах Messages
  audit-messages  проверка макетов Messages (структура, форматы, дубли, %N, BOM, height/vgRows)
  steps           добавление строк в Steps/en, дедупликация и исправление апострофов
  audit-steps     проверка Steps/en (структура, дубли, параметры, ключевые слова, апострофы)

Примеры:
  python tools/Translate/localization_tool.py scan-messages
  python tools/Translate/localization_tool.py audit-messages
  python tools/Translate/localization_tool.py apply-messages --no-translate
  python tools/Translate/localization_tool.py steps --plan temp/localization_impl/steps_plan.json
  python tools/Translate/localization_tool.py steps --deduplicate --fix-apostrophes
  python tools/Translate/localization_tool.py audit-steps
"""

import argparse
import html
import json
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

LANGUAGES = [
    "az", "bg", "de", "en", "es", "et", "fr", "hu", "hy", "it",
    "ka", "lt", "lv", "mn", "pl", "ro", "sl", "sv", "tr", "vi",
]

MESSAGE_FUNCTIONS = {
    "Локализовать",
    "ЛокализоватьСервер",
    "ПолучитьТекстСообщенияПользователю",
    "ПолучитьТекстСообщенияПользователюСервер",
    "ТекстСообщенияПользователюВызовСервера",
    "MCPЛокализоватьСтроку",
}

CLIENT_TRIM_FUNCTIONS = {
    "Локализовать",
    "MCPЛокализоватьСтроку",
    "ПолучитьТекстСообщенияПользователю",
}

MCP_DESCRIPTION_FUNCTIONS = {
    "MCPНовоеОписаниеИнструмента": 1,  # номер аргумента (0-based)
    "MCPНовоеСвойствоОписания": 2,
}

SCAN_ROOTS = [
    "VanessaAutomation", "features", "lib", "plugins", "locales",
    "examples", "training", "tools",
]

ZERO_WIDTH_CHARS = "\u200b\u200c\u200d\ufeff"

MESSAGES_TPL = "locales/Messages/Templates/{lang}/Ext/Template.xml"
STEPS_TPL = "locales/Steps/Templates/en/Ext/Template.xml"


# ---------------------------------------------------------------------------
# Общие функции XML/строк
# ---------------------------------------------------------------------------

def read_utf8_bom(path):
    """Возвращает (текст, был_ли_BOM)."""
    raw = path.read_bytes()
    has_bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig") if has_bom else raw.decode("utf-8")
    return text, has_bom


def write_utf8_bom(path, text):
    path.write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))


def detect_newline(text):
    return "\r\n" if "\r\n" in text else "\n"


def normalize_step_text(text):
    if text is None:
        return ""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    for ch in ZERO_WIDTH_CHARS:
        text = text.replace(ch, "")
    return text


def normalize_multi(text):
    if text is None:
        return ""
    return re.sub(r"\n[ \t]*\|", "\n", normalize_step_text(text))


def escape_xml_text(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


PLACEHOLDER_TOKEN_RE = re.compile(r"<%(\d+)>|(?<!<)%(\d+)")
HTML_ENTITY_RE = re.compile(r"&(?:[A-Za-z][A-Za-z0-9]+|#\d+|#x[0-9A-Fa-f]+);")


def placeholder_list(text):
    """Возвращает плейсхолдеры точной формы: <%N> и %N различаются, кратность сохраняется."""
    tokens = []
    for m in PLACEHOLDER_TOKEN_RE.finditer(text):
        if m.group(1) is not None:
            tokens.append("<%%%s>" % m.group(1))
        else:
            tokens.append("%%%s" % m.group(2))
    return sorted(tokens)


def placeholders_ok(key, translation):
    return placeholder_list(key) == placeholder_list(translation)


def cell_text(cell_body):
    """Берёт текст ячейки таблицы переводов; учитывает несколько v8:item в ячейке."""
    items = re.findall(r"(?s)<v8:item>(.*?)</v8:item>", cell_body)
    if not items:
        return ""
    raw = None
    for item in items:
        m_lang = re.search(r"(?s)<v8:lang>(.*?)</v8:lang>", item)
        m_content = re.search(r"(?s)<v8:content>(.*?)</v8:content>", item)
        if not m_content:
            continue
        lang = m_lang.group(1).strip() if m_lang else ""
        if lang == "ru":
            raw = m_content.group(1)
            break
        if raw is None:
            raw = m_content.group(1)
    if raw is None:
        return ""
    return html.unescape(raw)


ROWS_ITEM_RE = re.compile(r"(?s)<rowsItem>(.*?)</rowsItem>")
CELL_RE = re.compile(r"(?s)<c>\s*<c>\s*<f>([^<]*)</f>(.*?)</c>\s*</c>")


def parse_message_rows(text, require_cells=True):
    """Разбирает rowsItem макета сообщений.

    Возвращает список словарей: index, f1, f2, key, translation, malformed.
    """
    rows = []
    for m in ROWS_ITEM_RE.finditer(text):
        body = m.group(1)
        m_idx = re.search(r"<index>(\d+)</index>", body)
        if not m_idx:
            continue
        idx = int(m_idx.group(1))
        cells = CELL_RE.findall(body)
        if len(cells) < 2:
            rows.append({"index": idx, "malformed": True})
            continue
        f1, body1 = cells[0]
        f2, body2 = cells[1]
        rows.append({
            "index": idx,
            "f1": f1,
            "f2": f2,
            "key": cell_text(body1),
            "translation": cell_text(body2),
            "malformed": False,
        })
    return rows


def parse_steps_rows(text):
    rows = []
    for m in ROWS_ITEM_RE.finditer(text):
        body = m.group(1)
        m_idx = re.search(r"<index>(\d+)</index>", body)
        if not m_idx:
            continue
        idx = int(m_idx.group(1))
        cells = CELL_RE.findall(body)
        values = []
        formats = []
        for f, cell_body in cells:
            formats.append(f)
            values.append(cell_text(cell_body))
        rows.append({
            "index": idx,
            "formats": formats,
            "values": values,
        })
    return rows


def update_top_level_metadata(suffix, total_rows):
    """Меняет только верхнеуровневые height/vgRows (с одним табом), не форматные."""
    suffix = re.sub(
        r"(?m)^\t<height>\d+</height>",
        lambda m: "\t<height>%d</height>" % total_rows,
        suffix,
        count=1,
    )
    suffix = re.sub(
        r"(?m)^\t<vgRows>\d+</vgRows>",
        lambda m: "\t<vgRows>%d</vgRows>" % total_rows,
        suffix,
        count=1,
    )
    return suffix


def make_message_row(index, f1, f2, key, translation, nl):
    k = escape_xml_text(key)
    v = escape_xml_text(translation)
    return (
        "<rowsItem>" + nl + "\t\t<index>" + str(index) + "</index>" + nl +
        "\t\t<row>" + nl +
        "\t\t\t<c>" + nl + "\t\t\t\t<c>" + nl +
        "\t\t\t\t\t<f>" + str(f1) + "</f>" + nl +
        "\t\t\t\t\t<tl>" + nl + "\t\t\t\t\t\t<v8:item>" + nl +
        "\t\t\t\t\t\t\t<v8:lang>ru</v8:lang>" + nl +
        "\t\t\t\t\t\t\t<v8:content>" + k + "</v8:content>" + nl +
        "\t\t\t\t\t\t</v8:item>" + nl + "\t\t\t\t\t</tl>" + nl +
        "\t\t\t\t</c>" + nl + "\t\t\t</c>" + nl +
        "\t\t\t<c>" + nl + "\t\t\t\t<c>" + nl +
        "\t\t\t\t\t<f>" + str(f2) + "</f>" + nl +
        "\t\t\t\t\t<tl>" + nl + "\t\t\t\t\t\t<v8:item>" + nl +
        "\t\t\t\t\t\t\t<v8:lang>ru</v8:lang>" + nl +
        "\t\t\t\t\t\t\t<v8:content>" + v + "</v8:content>" + nl +
        "\t\t\t\t\t\t</v8:item>" + nl + "\t\t\t\t\t</tl>" + nl +
        "\t\t\t\t</c>" + nl + "\t\t\t</c>" + nl +
        "\t\t</row>" + nl + "\t</rowsItem>"
    )


def validate_xml(text, label):
    try:
        ET.fromstring(text)
    except Exception as e:
        raise ValueError("Некорректный XML %s: %s" % (label, e))


def count_formats(text):
    """Число непосредственных дочерних элементов format в корне макета."""
    root = ET.fromstring(text)
    return sum(1 for child in root if child.tag.split("}")[-1] == "format")


# ---------------------------------------------------------------------------
# BSL-сканер
# ---------------------------------------------------------------------------

def _is_ident_start(ch):
    return ch.isalpha() or ch == "_"


def _is_ident_char(ch):
    return ch.isalnum() or ch == "_"


def _skip_spaces_comments(s, i):
    n = len(s)
    while i < n:
        if s[i].isspace():
            i += 1
            continue
        if i + 1 < n and s[i] == "/" and s[i + 1] == "/":
            j = s.find("\n", i)
            i = n if j < 0 else j + 1
            continue
        break
    return i


def _parse_string_end(s, start):
    i = start + 1
    n = len(s)
    while i < n:
        if s[i] == '"':
            if i + 1 < n and s[i + 1] == '"':
                i += 2
                continue
            return i + 1
        i += 1
    return n


def _decode_literal(raw):
    if len(raw) < 2:
        return raw
    v = raw[1:-1].replace('""', '"')
    v = v.replace("\r\n", "\n").replace("\r", "\n")
    v = re.sub(r"\n[ \t]*\|", "\n", v)
    return v


def _extract_call(s, open_idx):
    """Возвращает (список аргументов, индекс закрывающей скобки) или (None, -1)."""
    args = []
    depth = 0
    start = open_idx + 1
    i = open_idx
    n = len(s)
    while i < n:
        c = s[i]
        if c == '"':
            i = _parse_string_end(s, i)
            continue
        if c == "/" and i + 1 < n and s[i + 1] == "/":
            j = s.find("\n", i)
            i = n if j < 0 else j
            continue
        if c == "(":
            depth += 1
            i += 1
            continue
        if c == ")":
            depth -= 1
            if depth == 0:
                args.append(s[start:i])
                return args, i
            i += 1
            continue
        if c == "," and depth == 1:
            args.append(s[start:i])
            start = i + 1
        i += 1
    return None, -1


def _extract_nstr_branch(value, lang="ru"):
    for part in value.split(";"):
        p = part.strip()
        if "=" not in p:
            continue
        code, rest = p.split("=", 1)
        if code.strip().lower() != lang:
            continue
        v = rest.strip()
        if len(v) >= 2 and v[0] == "'" and v[-1] == "'":
            return v[1:-1].replace("''", "'")
        if len(v) >= 2 and v[0] == '"' and v[-1] == '"':
            return v[1:-1].replace('""', '"')
        return v
    return None


def _eval_constant(expr):
    """Пытается вычислить строковое выражение BSL: литералы, +, скобки, НСтр/NStr."""
    i = 0
    n = len(expr)
    parts = []
    is_nstr = False
    note = None
    expect_term = True
    any_term = False

    while True:
        i = _skip_spaces_comments(expr, i)
        if i >= n:
            break
        if expect_term:
            if expr[i] == "(":
                depth = 1
                j = i + 1
                while j < n and depth > 0:
                    if expr[j] == '"':
                        j = _parse_string_end(expr, j)
                        continue
                    if expr[j] == "(":
                        depth += 1
                    elif expr[j] == ")":
                        depth -= 1
                    j += 1
                if depth != 0:
                    return None, False, None
                inner = expr[i + 1:j - 1]
                val, inner_nstr, inner_note = _eval_constant(inner)
                if val is None:
                    return None, False, None
                if inner_nstr:
                    is_nstr = True
                    note = inner_note
                parts.append(val)
                any_term = True
                expect_term = False
                i = j
                continue
            if expr[i] == '"':
                j = _parse_string_end(expr, i)
                parts.append(_decode_literal(expr[i:j]))
                any_term = True
                expect_term = False
                i = j
                continue
            if _is_ident_start(expr[i]):
                j = i
                while j < n and _is_ident_char(expr[j]):
                    j += 1
                ident = expr[i:j]
                k = _skip_spaces_comments(expr, j)
                if ident in ("НСтр", "NStr") and k < n and expr[k] == "(":
                    call_args, close_idx = _extract_call(expr, k)
                    if close_idx < 0 or not call_args:
                        return None, False, None
                    raw_arg = call_args[0].strip()
                    if raw_arg.startswith('"'):
                        end_arg = _parse_string_end(raw_arg, 0)
                        if end_arg != len(raw_arg):
                            return None, False, None
                        ns_value = _decode_literal(raw_arg)
                    else:
                        ns_value = raw_arg
                    branch = _extract_nstr_branch(ns_value, "ru")
                    if branch is None:
                        branch = ns_value
                    parts.append(branch)
                    is_nstr = True
                    note = ns_value
                    any_term = True
                    expect_term = False
                    i = close_idx + 1
                    continue
                return None, False, None
            return None, False, None
        else:
            if expr[i] == "+":
                expect_term = True
                i += 1
                continue
            if expr[i] == "/" and i + 1 < n and expr[i + 1] == "/":
                j = expr.find("\n", i)
                i = n if j < 0 else j + 1
                continue
            return None, False, None

    if not any_term or expect_term:
        return None, False, None
    return "".join(parts), is_nstr, note


def _line_number(text, pos):
    return text.count("\n", 0, pos) + 1


def _is_function_definition(text, pos):
    prefix = text[max(0, pos - 40):pos]
    m = re.search(r"(?:Функция|Процедура)\s*$", prefix)
    return m is not None


def _scan_bsl_source(rel_path, text, include_mcp=True):
    """Сканирует один BSL-файл. Возвращает список вызовов-словарей."""
    result = []
    i = 0
    n = len(text)
    is_local_exact = (
        rel_path.lower().endswith("objectmodule.bsl")
        or "/plugins/" in rel_path.lower()
        or "/featurereader/" in rel_path.lower()
    )

    while i < n:
        c = text[i]
        if c == '"':
            i = _parse_string_end(text, i)
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "/":
            j = text.find("\n", i)
            i = n if j < 0 else j + 1
            continue
        if _is_ident_start(c):
            j = i
            while j < n and _is_ident_char(text[j]):
                j += 1
            ident = text[i:j]
            if _is_function_definition(text, i):
                i = j
                continue
            k = _skip_spaces_comments(text, j)
            is_nstr_call = ident in ("НСтр", "NStr")
            target = (
                ident in MESSAGE_FUNCTIONS
                or (include_mcp and ident in MCP_DESCRIPTION_FUNCTIONS)
                or is_nstr_call
            )
            if target and k < n and text[k] == "(":
                args, close_idx = _extract_call(text, k)
                if close_idx >= 0 and args is not None:
                    if is_nstr_call:
                        raw_arg = args[0] if args else ""
                        val, _, _ = _eval_constant(raw_arg)
                        if val is not None:
                            result.append({
                                "file": rel_path,
                                "line": _line_number(text, i),
                                "function": ident,
                                "kind": "nstr_standalone",
                                "constant": True,
                                "value": val,
                                "key": "",
                                "raw_arg": raw_arg,
                            })
                        i = close_idx + 1
                        continue
                    if ident in MESSAGE_FUNCTIONS:
                        raw_arg = args[0] if args else ""
                        val, is_nstr, _ = _eval_constant(raw_arg)
                        client_trim = ident in CLIENT_TRIM_FUNCTIONS
                        if is_local_exact and ident == "ПолучитьТекстСообщенияПользователю":
                            client_trim = False
                        if val is not None:
                            if client_trim:
                                key = val.strip(" \t\r\n")
                            else:
                                key = val.replace("\r\n", "\n").replace("\r", "\n")
                            result.append({
                                "file": rel_path,
                                "line": _line_number(text, i),
                                "function": ident,
                                "kind": "nstr" if is_nstr else "literal",
                                "constant": True,
                                "value": val,
                                "key": key,
                                "raw_arg": raw_arg,
                            })
                            i = close_idx + 1
                            continue
                        result.append({
                            "file": rel_path,
                            "line": _line_number(text, i),
                            "function": ident,
                            "kind": "dynamic",
                            "constant": False,
                            "raw_arg": raw_arg,
                        })
                        # В аргументах динамического вызова может быть вложенный Локализовать.
                        i = k + 1
                        continue
                    else:
                        arg_idx = MCP_DESCRIPTION_FUNCTIONS[ident]
                        raw_arg = args[arg_idx] if len(args) > arg_idx else ""
                        val, is_nstr, _ = _eval_constant(raw_arg)
                        kind = "mcp_tool_description" if ident == "MCPНовоеОписаниеИнструмента" else "mcp_param_description"
                        if val is not None:
                            result.append({
                                "file": rel_path,
                                "line": _line_number(text, i),
                                "function": ident,
                                "kind": kind,
                                "constant": True,
                                "value": val,
                                "key": val.strip(" \t\r\n"),
                                "raw_arg": raw_arg,
                            })
                            i = close_idx + 1
                            continue
                        result.append({
                            "file": rel_path,
                            "line": _line_number(text, i),
                            "function": ident,
                            "kind": "dynamic",
                            "constant": False,
                            "raw_arg": raw_arg,
                        })
                        i = k + 1
                        continue
            i = j
            continue
        i += 1
    return result


def scan_code(root, include_mcp=True):
    files = []
    for rel_root in SCAN_ROOTS:
        base = root / rel_root
        if not base.exists():
            continue
        for path in base.rglob("*.bsl"):
            rel = path.relative_to(root).as_posix()
            low = rel.lower()
            if "/temp/" in low or "помощникперевода" in low or "servicebases" in low:
                continue
            files.append(path)
    files = sorted(set(files), key=lambda p: p.relative_to(root).as_posix())

    calls = []
    for path in files:
        rel = path.relative_to(root).as_posix()
        try:
            text = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            text = path.read_text(encoding="utf-8-sig", errors="replace")
        calls.extend(_scan_bsl_source(rel, text, include_mcp=include_mcp))

    standalone_nstr = [c for c in calls if c.get("kind") == "nstr_standalone"]
    loc_calls = [c for c in calls if c.get("kind") != "nstr_standalone"]
    const_calls = [c for c in loc_calls if c.get("constant")]
    dynamic_calls = [c for c in loc_calls if not c.get("constant")]
    keys = sorted({c["key"] for c in const_calls if c.get("key", "") != ""})
    mcp_tools = [c for c in const_calls if c.get("kind") == "mcp_tool_description"]
    mcp_params = [c for c in const_calls if c.get("kind") == "mcp_param_description"]
    return {
        "files": len(files),
        "calls": len(loc_calls),
        "constant": len(const_calls),
        "dynamic": len(dynamic_calls),
        "nstr": sum(1 for c in const_calls if c.get("kind") == "nstr"),
        "standalone_nstr": len(standalone_nstr),
        "keys": keys,
        "calls_detail": calls,
        "mcp_tools": mcp_tools,
        "mcp_params": mcp_params,
    }


# ---------------------------------------------------------------------------
# Проверка/загрузка макетов
# ---------------------------------------------------------------------------

def load_template_rows(root, lang):
    path = root / MESSAGES_TPL.format(lang=lang)
    text, has_bom = read_utf8_bom(path)
    rows = parse_message_rows(text)
    return path, text, has_bom, rows


def template_keys(root, lang):
    _, _, _, rows = load_template_rows(root, lang)
    keys = set()
    for row in rows:
        if row.get("index") == 0 or row.get("malformed"):
            continue
        keys.add(normalize_multi(row.get("key", "")))
    return keys


def parse_plan_messages(path):
    raw = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    langs = None
    missing = {}
    code_keys = []
    if isinstance(raw, dict):
        for key in ("Langs", "langs", "languages"):
            if key in raw:
                langs = list(raw[key])
                break
        src_missing = raw.get("Missing") or raw.get("missing") or {}
        if isinstance(src_missing, dict):
            for lang in LANGUAGES:
                if lang in src_missing:
                    missing[lang] = list(src_missing[lang])
        keys_any = raw.get("Missing") if not isinstance(src_missing, dict) else None
        for key in ("CodeKeys", "codeKeys", "Keys", "keys"):
            if key in raw and isinstance(raw[key], list):
                code_keys.extend(str(x) for x in raw[key])
                break
        if isinstance(raw.get("Keys"), list) and not missing:
            for lang in LANGUAGES:
                missing[lang] = [str(x) for x in raw["Keys"]]
    elif isinstance(raw, list):
        vals = [str(x) for x in raw]
        for lang in LANGUAGES:
            missing[lang] = vals
    return {
        "langs": langs or LANGUAGES,
        "missing": missing,
        "source_keys": set(code_keys),
    }


def load_overrides(path):
    """Формат: список {lang,k,v} или {lang: {key: value}}."""
    if not path:
        return {}
    raw = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    result = {}
    if isinstance(raw, dict):
        for lang, items in raw.items():
            if isinstance(items, dict):
                result[lang] = {str(k): str(v) for k, v in items.items()}
    elif isinstance(raw, list):
        for item in raw:
            if not isinstance(item, dict) or "lang" not in item or "k" not in item:
                continue
            result.setdefault(item["lang"], {})[str(item["k"])] = str(item.get("v", ""))
    return result


def load_translations_dir(path, langs):
    result = {lang: {} for lang in langs}
    if not path:
        return result
    base = Path(path)
    for lang in langs:
        p = base / ("%s.jsonl" % lang)
        if not p.exists():
            continue
        for line in p.read_text(encoding="utf-8-sig").splitlines():
            if not line.strip():
                continue
            try:
                pairs = json.loads(line)
            except Exception:
                continue
            for pair in pairs:
                if isinstance(pair, dict) and "k" in pair and "v" in pair:
                    result[lang][str(pair["k"])] = str(pair["v"])
    return result


def save_translation_entries(path, lang, entries):
    if not path or not entries:
        return
    base = Path(path)
    base.mkdir(parents=True, exist_ok=True)
    line = json.dumps(entries, ensure_ascii=False, separators=(",", ":")) + "\n"
    with (base / ("%s.jsonl" % lang)).open("a", encoding="utf-8") as f:
        f.write(line)


# ---------------------------------------------------------------------------
# Перевод through Google
# ---------------------------------------------------------------------------

PLACEHOLDER_RE = re.compile(r"<%(\d+)>|(?<!<)%(\d+)|\\n")


def _mask_placeholders(text):
    mapping = []

    def repl(m):
        token = "ZZP%dZZ" % len(mapping)
        mapping.append((token, m.group(0)))
        return token

    masked = PLACEHOLDER_RE.sub(repl, text)
    return masked, mapping


def _restore_placeholders(text, mapping):
    for token, original in mapping:
        text = text.replace(token, original)
    return text


def _google_translate_raw(text, lang, timeout=30):
    url = "https://translate.googleapis.com/translate_a/single"
    data = urllib.parse.urlencode({
        "client": "gtx",
        "sl": "ru",
        "tl": lang,
        "dt": "t",
        "q": text,
    }).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        raw = response.read().decode("utf-8")
    parsed = json.loads(raw)
    if isinstance(parsed, list) and parsed and isinstance(parsed[0], list):
        chunks = []
        for seg in parsed[0]:
            if isinstance(seg, list) and seg and seg[0]:
                chunks.append(seg[0])
        return "".join(chunks)
    if isinstance(parsed, str):
        return parsed
    raise ValueError("Неожиданный ответ переводчика")


def _google_translate_line(text, lang):
    if not text or not re.search(r"[А-Яа-яЁё]", text):
        return text
    masked, mapping = _mask_placeholders(text)
    last = ""
    for attempt in range(5):
        try:
            raw = _google_translate_raw(masked, lang)
        except Exception:
            if attempt == 4:
                raise
            time.sleep(min(10, 2 ** (attempt + 1)))
            continue
        candidate = _restore_placeholders(raw, mapping)
        last = candidate
        if candidate and placeholders_ok(text, candidate):
            return candidate
        time.sleep(0.4)
    raise ValueError("Не удалось перевести [%s]: %s => %s" % (lang, text, last))


def translate_text(text, lang):
    if "\n" in text:
        lines = text.split("\n")
        return "\n".join(_google_translate_line(line, lang) if line else "" for line in lines)
    return _google_translate_line(text, lang)


# ---------------------------------------------------------------------------
# scan-messages
# ---------------------------------------------------------------------------

def cmd_scan_messages(args, root):
    data = scan_code(root, include_mcp=not args.no_mcp)
    keys = set(data["keys"])
    template_info = {}
    discrepancies = {}
    for lang in LANGUAGES:
        path = root / MESSAGES_TPL.format(lang=lang)
        if not path.exists():
            template_info[lang] = {"exists": False}
            continue
        text, has_bom = read_utf8_bom(path)
        rows = parse_message_rows(text)
        tkeys = set()
        dup = 0
        malformed = 0
        for row in rows:
            if row.get("malformed"):
                malformed += 1
                continue
            if row.get("index") == 0:
                continue
            k = normalize_multi(row.get("key", ""))
            if k in tkeys:
                dup += 1
            tkeys.add(k)
        missing = sorted(keys - tkeys)
        orphan = sorted(tkeys - keys)
        discrepancies[lang] = {
            "missing_keys": missing,
            "orphan_keys": orphan,
            "missing_count": len(missing),
            "orphan_count": len(orphan),
        }
        template_info[lang] = {
            "rows": len(rows),
            "unique_keys": len(tkeys),
            "duplicates": dup,
            "malformed": malformed,
            "bom": has_bom,
            "missing_code_keys": len(missing),
            "orphan_keys": len(orphan),
        }

    mcp_tool_keys = {c["key"] for c in data["mcp_tools"] if c.get("key")}
    mcp_param_keys = {c["key"] for c in data["mcp_params"] if c.get("key")}
    en_keys = template_keys(root, "en") if (root / MESSAGES_TPL.format(lang="en")).exists() else set()

    summary = {
        "files": data["files"],
        "calls": data["calls"],
        "constant": data["constant"],
        "dynamic": data["dynamic"],
        "nstr": data["nstr"],
        "standalone_nstr": data["standalone_nstr"],
        "unique_keys": len(keys),
        "mcp": {
            "tool_descriptions": len(data["mcp_tools"]),
            "tool_description_unique_keys": len(mcp_tool_keys),
            "tool_descriptions_covered_en": len((mcp_tool_keys & en_keys) - {""}),
            "tool_descriptions_missing_en": len(mcp_tool_keys - en_keys),
            "parameter_descriptions": len(data["mcp_params"]),
            "parameter_description_unique_keys": len(mcp_param_keys),
            "parameter_descriptions_covered_en": len((mcp_param_keys & en_keys) - {""}),
            "parameter_descriptions_missing_en": len(mcp_param_keys - en_keys),
        },
        "templates": template_info,
        "missing_by_language": {lang: discrepancies[lang]["missing_count"] for lang in LANGUAGES},
    }

    out_data = {
        "summary": summary,
        "keys": sorted(keys),
        "missing_by_language": {lang: discrepancies[lang]["missing_keys"] for lang in LANGUAGES},
        "orphan_by_language": {lang: discrepancies[lang]["orphan_keys"] for lang in LANGUAGES},
        "mcp_tool_keys": sorted(mcp_tool_keys),
        "mcp_param_keys": sorted(mcp_param_keys),
        "dynamic_calls": [
            {"file": c["file"], "line": c["line"], "function": c["function"], "raw_arg": c.get("raw_arg", "")}
            for c in data["calls_detail"] if not c.get("constant")
        ],
        "standalone_nstr": [
            {"file": c["file"], "line": c["line"], "function": c["function"],
             "raw_arg": c.get("raw_arg", ""), "value": c.get("value", "")}
            for c in data["calls_detail"] if c.get("kind") == "nstr_standalone"
        ],
    }

    if args.output:
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output).write_text(
            json.dumps(out_data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    print("BSL: files=%d, calls=%d, constant=%d, dynamic=%d, nstr=%d, standalone_nstr=%d, unique_keys=%d" % (
        data["files"], data["calls"], data["constant"], data["dynamic"], data["nstr"],
        data["standalone_nstr"], len(keys)))
    mcp = summary["mcp"]
    print("MCP: tool_descriptions=%d (covered_en=%d, missing_en=%d), parameter_descriptions=%d (covered_en=%d, missing_en=%d)" % (
        mcp["tool_descriptions"], mcp["tool_descriptions_covered_en"], mcp["tool_descriptions_missing_en"],
        mcp["parameter_descriptions"], mcp["parameter_descriptions_covered_en"], mcp["parameter_descriptions_missing_en"]))
    for lang in LANGUAGES:
        ti = template_info[lang]
        if not ti.get("exists", True):
            print("  %s: template not found" % lang)
            continue
        print("  %s: rows=%d unique=%d dups=%d missing_code=%d orphan=%d bom=%s" % (
            lang, ti["rows"], ti["unique_keys"], ti["duplicates"], ti["missing_code_keys"], ti["orphan_keys"], ti["bom"]))
    if args.output:
        print("JSON: %s" % args.output)
    if args.fail_on_missing and any(discrepancies[lang]["missing_count"] for lang in LANGUAGES):
        return 2
    return 0


# ---------------------------------------------------------------------------
# apply-messages
# ---------------------------------------------------------------------------

def _make_translation_resolver(lang, overrides, translations, use_translate, cache_updates):
    def resolve(key, existing_translation=None, is_missing=False):
        override = overrides.get(lang, {}).get(key)
        if override is not None:
            tr = normalize_multi(override)
            if not placeholders_ok(key, tr):
                raise ValueError("Несовпадение плейсхолдеров в overrides [%s]: %s => %s" % (lang, key, tr))
            return tr
        if existing_translation is not None:
            tr = normalize_multi(existing_translation)
            if tr and placeholders_ok(key, tr):
                return tr
        cached = translations.get(lang, {}).get(key)
        if cached is not None and placeholders_ok(key, normalize_multi(cached)):
            return normalize_multi(cached)
        if use_translate:
            tr = normalize_multi(translate_text(key, lang))
            if not placeholders_ok(key, tr):
                raise ValueError("Несовпадение плейсхолдеров после перевода [%s]: %s => %s" % (lang, key, tr))
            cache_updates.setdefault(lang, []).append({"k": key, "v": tr})
            return tr
        if is_missing:
            return "Translation not found"
        raise ValueError("Несовпадение плейсхолдеров в существующем переводе [%s]: %s => %s" % (lang, key, existing_translation))
    return resolve


def _apply_one_language(root, lang, source_keys, plan_missing, overrides, translations,
                        use_translate, dry_run, cache_updates):
    path = root / MESSAGES_TPL.format(lang=lang)
    if not path.exists():
        return {"lang": lang, "error": "template not found"}
    text, has_bom = read_utf8_bom(path)
    matches = list(ROWS_ITEM_RE.finditer(text))
    if len(matches) < 2:
        raise ValueError("%s: нет строк данных" % path)
    prefix = text[:matches[0].end()]
    suffix = text[matches[-1].end():]
    nl = detect_newline(text)
    format_count = count_formats(text)

    order = []
    rows = {}
    duplicate_count = 0
    malformed = 0
    valid_f1 = Counter()
    valid_f2 = Counter()
    parsed_rows = parse_message_rows(text)
    for row in parsed_rows:
        if row.get("malformed") or row.get("index") == 0:
            continue
        f1 = str(row.get("f1", ""))
        f2 = str(row.get("f2", ""))
        if f1.isdigit() and int(f1) < format_count:
            valid_f1[int(f1)] += 1
        if f2.isdigit() and int(f2) < format_count:
            valid_f2[int(f2)] += 1
    fallback_f1 = str(valid_f1.most_common(1)[0][0]) if valid_f1 else "0"
    fallback_f2 = str(valid_f2.most_common(1)[0][0]) if valid_f2 else ("2" if format_count > 2 else "0")
    repaired_formats = 0

    for row in parsed_rows:
        if row.get("malformed"):
            malformed += 1
            continue
        if row.get("index") == 0:
            continue
        raw_key = normalize_multi(row["key"])
        if source_keys:
            if raw_key in source_keys:
                key = raw_key
            else:
                stripped = raw_key.strip(" \t\r\n")
                key = stripped if stripped in source_keys else raw_key
        else:
            key = raw_key
        if key == "":
            continue
        tr = normalize_multi(row.get("translation", ""))
        if key in rows:
            duplicate_count += 1
        else:
            order.append(key)
        f1 = str(row.get("f1", fallback_f1))
        f2 = str(row.get("f2", fallback_f2))
        if not (f1.isdigit() and int(f1) < format_count):
            f1 = fallback_f1
            repaired_formats += 1
        if not (f2.isdigit() and int(f2) < format_count):
            f2 = fallback_f2
            repaired_formats += 1
        rows[key] = {"f1": f1, "f2": f2, "tr": tr}
    if malformed:
        raise ValueError("%s: найдено malformed строк: %d" % (path, malformed))

    if plan_missing is not None:
        missing = [str(k) for k in plan_missing if str(k) not in rows]
    else:
        missing = sorted(k for k in source_keys if k not in rows and k != "")
        # сохраняем порядок как в source_keys (уже отсортирован scan_code)

    resolver = _make_translation_resolver(
        lang, overrides, translations, use_translate, cache_updates
    )
    translated_count = 0

    for key in order:
        row = rows[key]
        tr = resolver(key, existing_translation=row["tr"], is_missing=False)
        if key.endswith(" ") and not tr.endswith(" "):
            tr += " "
        row["tr"] = tr

    for key in missing:
        tr = resolver(key, existing_translation=None, is_missing=True)
        if key.endswith(" ") and not tr.endswith(" "):
            tr += " "
        rows[key] = {"f1": fallback_f1, "f2": fallback_f2, "tr": tr}
        order.append(key)
        translated_count += 1

    out = []
    out.append(prefix)
    idx = 1
    for key in order:
        r = rows[key]
        out.append(nl + "\t")
        out.append(make_message_row(idx, r["f1"], r["f2"], key, r["tr"], nl))
        idx += 1
    total_rows = idx
    suffix = update_top_level_metadata(suffix, total_rows)
    out.append(suffix)
    new_text = "".join(out)
    validate_xml(new_text, MESSAGES_TPL.format(lang=lang))

    if not dry_run:
        write_utf8_bom(path, new_text)
    return {
        "lang": lang,
        "existing": len(rows) - len(missing),
        "dups_removed": duplicate_count,
        "repaired_formats": repaired_formats,
        "added": len(missing),
        "rows": total_rows,
        "placeholders": "ok",
        "dry_run": dry_run,
    }


def cmd_apply_messages(args, root):
    plan_missing = None
    source_keys = set()
    langs = LANGUAGES
    if args.plan:
        plan = parse_plan_messages(args.plan)
        langs = plan["langs"]
        plan_missing = plan["missing"]
        source_keys = set(plan["source_keys"])
        # Missing keys также могут быть источником точного ключа с пробелом.
        for lang in langs:
            source_keys.update(str(k) for k in plan_missing.get(lang, []))
        if args.languages:
            requested = [x.strip() for x in args.languages.split(",") if x.strip()]
            for lang in requested:
                if lang not in LANGUAGES:
                    raise ValueError("Неизвестный язык: %s" % lang)
            langs = requested
    else:
        scan = scan_code(root, include_mcp=not args.no_mcp)
        source_keys = set(scan["keys"]) if not args.no_mcp else set(scan["keys"])
        # При --no-mcp отфильтруем MCP-описания.
        if args.no_mcp:
            non_mcp = set(scan["keys"]) - {c["key"] for c in scan["mcp_tools"]} - {c["key"] for c in scan["mcp_params"]}
            source_keys = non_mcp
        if args.languages:
            langs = [x.strip() for x in args.languages.split(",") if x.strip()]
            for lang in langs:
                if lang not in LANGUAGES:
                    raise ValueError("Неизвестный язык: %s" % lang)
        else:
            langs = LANGUAGES
        # Если план не задан и languages не все — Missing считаем по source_keys.

    overrides = load_overrides(args.overrides)
    translations = load_translations_dir(args.translations_dir, langs)
    cache_updates = {}
    summaries = []
    for lang in langs:
        if lang not in LANGUAGES:
            raise ValueError("Неизвестный язык: %s" % lang)
        miss_for_lang = None
        if plan_missing is not None:
            if lang in plan_missing:
                miss_for_lang = plan_missing[lang]
            else:
                miss_for_lang = []
        summaries.append(_apply_one_language(
            root, lang, source_keys, miss_for_lang, overrides, translations,
            (not args.no_translate and not args.dry_run), args.dry_run, cache_updates
        ))

    if args.translations_dir and cache_updates and not args.dry_run:
        for lang, entries in cache_updates.items():
            save_translation_entries(args.translations_dir, lang, entries)

    for s in summaries:
        if "error" in s:
            print("%s: ERROR %s" % (s["lang"], s["error"]))
        else:
            print("%s: existing=%d added=%d dups=%d formats_repaired=%d rows=%d placeholders=ok dry_run=%s" % (
                s["lang"], s["existing"], s["added"], s["dups_removed"], s["repaired_formats"], s["rows"], s["dry_run"]))
    errors = [s for s in summaries if "error" in s]
    return 1 if errors else 0


# ---------------------------------------------------------------------------
# audit-messages
# ---------------------------------------------------------------------------

def cmd_audit_messages(args, root):
    langs = [x.strip() for x in args.languages.split(",") if x.strip()] if args.languages else LANGUAGES
    scan_keys = set(scan_code(root, include_mcp=True)["keys"])
    all_sets = {}
    problems = 0
    audit_rows = []
    for lang in langs:
        path = root / MESSAGES_TPL.format(lang=lang)
        if not path.exists():
            print("%s: template not found" % lang)
            problems += 1
            continue
        try:
            text, has_bom = read_utf8_bom(path)
            validate_xml(text, str(path))
        except Exception as e:
            print("%s: XML/BOM ERROR: %s" % (lang, e))
            problems += 1
            continue
        matches = list(ROWS_ITEM_RE.finditer(text))
        rows = parse_message_rows(text)
        format_count = count_formats(text)
        issues = []
        if not has_bom:
            issues.append("нет UTF-8 BOM")
        rows_count = len(rows)
        h_match = re.search(r"(?m)^\t<height>(\d+)</height>", text)
        vg_match = re.search(r"(?m)^\t<vgRows>(\d+)</vgRows>", text)
        height = int(h_match.group(1)) if h_match else None
        vgrows = int(vg_match.group(1)) if vg_match else None
        if height != rows_count:
            issues.append("height=%s != rows=%d" % (height, rows_count))
        if vgrows != rows_count:
            issues.append("vgRows=%s != rows=%d" % (vgrows, rows_count))

        keys = set()
        duplicates = 0
        malformed = 0
        pipe_markers = 0
        placeholder_diff = 0
        placeholder_examples = []
        html_entities = 0
        html_examples = []
        bad_index = 0
        bad_format_refs = 0
        empty_translations = 0
        translation_not_found = 0
        for pos, row in enumerate(rows):
            if row.get("malformed"):
                malformed += 1
                continue
            idx = row.get("index", -1)
            if idx != pos:
                bad_index += 1
            if idx == 0:
                continue
            for f in (str(row.get("f1", "")), str(row.get("f2", ""))):
                if not (f.isdigit() and int(f) < format_count):
                    bad_format_refs += 1
            raw_key = row.get("key", "")
            tr = row.get("translation", "")
            if re.search(r"\n[ \t]*\|", raw_key) or re.search(r"\n[ \t]*\|", tr):
                pipe_markers += 1
            if any(ch in raw_key or ch in tr for ch in ZERO_WIDTH_CHARS):
                issues.append("zero-width в строке %d" % idx)
            nk = normalize_multi(raw_key)
            nt = normalize_multi(tr)
            if nk in keys:
                duplicates += 1
            keys.add(nk)
            if nt.strip() == "":
                empty_translations += 1
            if "Translation not found" in nt:
                translation_not_found += 1
            if not placeholders_ok(nk, nt):
                placeholder_diff += 1
                if len(placeholder_examples) < 3:
                    placeholder_examples.append("idx=%d key=[%s] val=[%s]" % (idx, nk, nt))
            if HTML_ENTITY_RE.search(nk) or HTML_ENTITY_RE.search(nt):
                html_entities += 1
                if len(html_examples) < 3:
                    html_examples.append("idx=%d key=[%s] val=[%s]" % (idx, nk, nt))

        code_missing = sorted(scan_keys - keys)
        if code_missing:
            examples = ", ".join(k[:80] for k in code_missing[:3])
            issues.append("нет ключей из кода: %d (например: %s)" % (len(code_missing), examples))
        if malformed:
            issues.append("malformed rows=%d" % malformed)
        if bad_index:
            issues.append("нарушена нумерация индексов: %d" % bad_index)
        if bad_format_refs:
            issues.append("ссылки на отсутствующий формат <f>: %d (форматов=%d)" % (bad_format_refs, format_count))
        if duplicates:
            issues.append("дублей ключей: %d" % duplicates)
        if pipe_markers:
            issues.append("маркеров продолжения |: %d" % pipe_markers)
        if placeholder_diff:
            issues.append("несовпадение плейсхолдеров <%%N>/%%N с кратностью: %d" % placeholder_diff)
        if html_entities:
            issues.append("HTML-сущности в тексте (двойное экранирование): %d" % html_entities)
        if empty_translations:
            issues.append("пустых переводов: %d" % empty_translations)
        if translation_not_found:
            issues.append("Translation not found: %d" % translation_not_found)

        all_sets[lang] = keys
        ok = len(issues) == 0
        if not ok:
            problems += 1
        print("%s: rows=%d unique=%d dups=%d badIdx=%d fmtBad=%d pipe=%d phDiff=%d htmlEnt=%d codeMissing=%d height=%s/%s vgRows=%s bom=%s OK=%s" % (
            lang, rows_count, len(keys), duplicates, bad_index, bad_format_refs, pipe_markers, placeholder_diff,
            html_entities, len(code_missing), height, rows_count, vgrows, has_bom, ok))
        for issue in issues:
            print("   ! " + issue)
        for ex in placeholder_examples:
            print("   PH: " + ex)
        for ex in html_examples:
            print("   HTML: " + ex)
        audit_rows.append({
            "lang": lang, "rows": rows_count, "unique_keys": len(keys), "duplicates": duplicates,
            "bad_index": bad_index, "bad_format_refs": bad_format_refs,
            "format_count": format_count, "pipe_markers": pipe_markers,
            "placeholder_diff": placeholder_diff, "html_entities": html_entities,
            "code_missing": len(code_missing),
            "height": height, "vgrows": vgrows,
            "bom": has_bom, "issues": issues,
        })

    # Сравнение наборов ключей между языками
    if len(all_sets) > 1:
        base_lang = langs[0] if langs[0] in all_sets else next(iter(all_sets))
        base_set = all_sets[base_lang]
        for lang, keys in all_sets.items():
            if keys != base_set:
                missing = len(base_set - keys)
                extra = len(keys - base_set)
                print("%s: набор ключей отличается от %s: missing=%d extra=%d" % (lang, base_lang, missing, extra))
                problems += 1

    if args.json:
        Path(args.json).write_text(json.dumps(audit_rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Templates with problems: %d" % problems)
    return 1 if problems else 0


# ---------------------------------------------------------------------------
# steps / audit-steps
# ---------------------------------------------------------------------------

def make_step_cell(nl, fmt, text):
    esc = escape_xml_text(text)
    if text == "":
        return (
            "<c>" + nl + "\t\t\t\t<c>" + nl + "\t\t\t\t\t<f>" + str(fmt) + "</f>" + nl +
            "\t\t\t\t\t<tl/>" + nl + "\t\t\t\t</c>" + nl + "\t\t\t</c>"
        )
    return (
        "<c>" + nl + "\t\t\t\t<c>" + nl + "\t\t\t\t\t<f>" + str(fmt) + "</f>" + nl +
        "\t\t\t\t\t<tl>" + nl + "\t\t\t\t\t\t<v8:item>" + nl +
        "\t\t\t\t\t\t\t<v8:lang>ru</v8:lang>" + nl +
        "\t\t\t\t\t\t\t<v8:content>" + esc + "</v8:content>" + nl +
        "\t\t\t\t\t\t</v8:item>" + nl + "\t\t\t\t\t</tl>" + nl +
        "\t\t\t\t</c>" + nl + "\t\t\t</c>"
    )


def make_step_row(nl, index, c1, c2, c3, c4):
    cells = [
        make_step_cell(nl, "10", c1),
        make_step_cell(nl, "11", c2),
        make_step_cell(nl, "12", c3),
        make_step_cell(nl, "13", c4),
    ]
    return (
        "<rowsItem>" + nl + "\t\t<index>" + str(index) + "</index>" + nl +
        "\t\t<row>" + nl + "\t\t\t" + (nl + "\t\t\t").join(cells) +
        nl + "\t\t</row>" + nl + "\t</rowsItem>"
    )


def _first_line(text):
    return text.replace("\r", "").split("\n")[0].strip().lower()


def normalize_step_form(text):
    """Нормализует представление шага как FeatureReader (без содержимого параметров)."""
    first = text.replace("\r", "").split("\n")[0]
    first = re.sub(r'"[^"]*"', '"<p>"', first)
    first = re.sub(r"'[^']*'", "'<p>'", first)
    first = re.sub(r"\s+", " ", first).strip().lower()
    return first


def _replace_cell_content(block, cell_index, new_text):
    matches = list(CELL_RE.finditer(block))
    if len(matches) <= cell_index:
        return block
    m = matches[cell_index]
    cell = m.group(0)
    nl = "\r\n" if "\r\n" in cell else "\n"
    normalized = new_text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", nl)
    new_cell = re.sub(
        r"(?s)<v8:content>.*?</v8:content>",
        lambda _m: "<v8:content>" + escape_xml_text(normalized) + "</v8:content>",
        cell,
        count=1,
    )
    return block[:m.start()] + new_cell + block[m.end():]


def _deduplicate_steps_text(text):
    matches = list(ROWS_ITEM_RE.finditer(text))
    if len(matches) < 2:
        return text, [], 0
    prefix = text[:matches[0].end()]
    sep = text[matches[0].end():matches[1].start()]
    suffix = text[matches[-1].end():]
    kept = []
    seen = set()
    removed = []
    for m in matches[1:]:
        block = m.group(0)
        parsed = parse_steps_rows(block)
        if not parsed or len(parsed[0]["values"]) < 4:
            kept.append(block)
            continue
        row = parsed[0]
        idx = row["index"]
        c1, c2 = row["values"][0], row["values"][1]
        if c2.strip() == "Категория шагов":
            key = "cat:" + c1.strip().lower()
        elif c2.strip() == "Специальный текст":
            key = "special:" + _first_line(c1)
        else:
            key = normalize_step_form(c1)
        if key in seen:
            removed.append(idx)
            continue
        seen.add(key)
        kept.append(block)
    out = [prefix]
    new_idx = 1
    for block in kept:
        block = re.sub(r"<index>\d+</index>", "<index>%d</index>" % new_idx, block, count=1)
        out.append(sep)
        out.append(block)
        new_idx += 1
    suffix = update_top_level_metadata(suffix, new_idx)
    out.append(suffix)
    return "".join(out), removed, new_idx


def _fix_first_line_apostrophes(text):
    head, sep, tail = text.partition("\n")
    if "'" not in head:
        return text
    return head.replace("'", "\u2019") + sep + tail


def _fix_c3_apostrophes_text(text):
    matches = list(ROWS_ITEM_RE.finditer(text))
    if not matches:
        return text, 0
    out = []
    last = 0
    fixed = 0
    for m in matches:
        block = m.group(0)
        parsed = parse_steps_rows(block)
        if parsed and parsed[0]["index"] != 0 and len(parsed[0]["values"]) >= 4:
            vals = parsed[0]["values"]
            if vals[1].strip() != "Категория шагов" and "'" in vals[2].replace("\r", "").split("\n")[0]:
                new_c3 = _fix_first_line_apostrophes(vals[2])
                block = _replace_cell_content(block, 2, new_c3)
                fixed += 1
        out.append(text[last:m.start()])
        out.append(block)
        last = m.end()
    out.append(text[last:])
    return "".join(out), fixed


def _append_steps_plan(text, plan_rows, fix_apostrophes=False):
    matches = list(ROWS_ITEM_RE.finditer(text))
    if len(matches) < 2:
        raise ValueError("В макете Steps нет строк")
    last_end = matches[-1].end()
    prefix = text[:last_end]
    suffix = text[last_end:]
    nl = detect_newline(text)
    existing = parse_steps_rows(text)
    last_idx = 0
    existing_forms = set()
    for row in existing:
        if row["index"] == 0:
            continue
        last_idx = max(last_idx, row["index"])
        vals = row["values"]
        if vals and vals[0].strip():
            existing_forms.add(normalize_step_form(vals[0]))
    accepted = set()
    skipped = 0
    added = 0
    out = [prefix]
    next_idx = last_idx + 1
    for row in plan_rows:
        c1 = normalize_step_text(row["C1"]).strip(" \t\r\n")
        c2 = normalize_step_text(row["C2"]).strip(" \t\r\n")
        c3 = normalize_step_text(row["C3"]).strip(" \t\r\n")
        c4 = normalize_step_text(row["C4"]).strip(" \t\r\n")
        if not c1 or not c3:
            raise ValueError("Строка плана с пустыми C1/C3: %s" % row)
        if fix_apostrophes:
            c3 = _fix_first_line_apostrophes(c3)
        form = normalize_step_form(c1)
        if form in existing_forms or form in accepted:
            skipped += 1
            continue
        accepted.add(form)
        out.append(nl + "\t")
        out.append(make_step_row(nl, next_idx, c1, c2, c3, c4))
        next_idx += 1
        added += 1
    suffix = update_top_level_metadata(suffix, next_idx)
    out.append(suffix)
    return "".join(out), added, skipped, next_idx


def _load_steps_plan(path):
    raw = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if isinstance(raw, dict):
        rows = raw.get("Rows") or raw.get("rows") or raw.get("Steps") or raw.get("steps")
    else:
        rows = raw
    if not isinstance(rows, list):
        raise ValueError("План шагов должен содержать массив Rows")
    result = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        def getv(names):
            for name in names:
                if name in row:
                    return str(row[name] if row[name] is not None else "")
            return ""
        c1 = getv(["C1", "c1", "Presentation", "presentation"])
        c2 = getv(["C2", "c2", "Description", "description"])
        c3 = getv(["C3", "c3", "Translation", "translation"])
        c4 = getv(["C4", "c4", "DescriptionEn", "description_en"])
        result.append({"C1": c1, "C2": c2, "C3": c3, "C4": c4})
    return result


def cmd_steps(args, root):
    path = root / STEPS_TPL
    if not path.exists():
        print("Steps template not found: %s" % path)
        return 1
    if not args.plan and not args.deduplicate and not args.fix_apostrophes:
        print("Укажите --plan <файл JSON>, --deduplicate и/или --fix-apostrophes")
        return 2
    plan_rows = []
    if args.plan:
        try:
            plan_rows = _load_steps_plan(args.plan)
        except Exception as e:
            print("Ошибка плана: %s" % e)
            return 1

    text, has_bom = read_utf8_bom(path)
    removed = []
    fixed = 0
    total_rows = len(parse_steps_rows(text))
    if args.deduplicate:
        text, removed, total_rows = _deduplicate_steps_text(text)
    if args.fix_apostrophes:
        text, fixed = _fix_c3_apostrophes_text(text)
    added = 0
    skipped = 0
    if args.plan:
        text, added, skipped, total_rows = _append_steps_plan(text, plan_rows, args.fix_apostrophes)
    validate_xml(text, STEPS_TPL)
    if not args.dry_run:
        write_utf8_bom(path, text)
    print("steps: added=%d skipped_duplicates=%d deduplicated=%d apostrophes_fixed=%d rows=%d dry_run=%s" % (
        added, skipped, len(removed), fixed, total_rows, args.dry_run))
    if removed:
        print("  removed indices: " + ",".join(str(x) for x in removed))
    return 0


def _param_count(line):
    i = 0
    n = len(line)
    count = 0
    while i < n:
        c = line[i]
        if c in ('"', "'"):
            j = i + 1
            closed = False
            while j < n:
                if line[j] == "\\":
                    j += 2
                    continue
                if line[j] == c:
                    if j + 1 < n and line[j + 1] == c:
                        j += 2
                        continue
                    j += 1
                    closed = True
                    break
                j += 1
            if closed:
                count += 1
                i = j
            else:
                i += 1
            continue
        start = i
        while i < n and line[i] not in ('"', "'"):
            i += 1
        chunk = line[start:i]
        for w in re.findall(r"\S+", chunk):
            if re.fullmatch(r"\d{2}\.\d{2}\.(?:\d{2}|\d{4})", w) or re.fullmatch(r"[+-]?\d+(?:[.,]\d+)?", w):
                count += 1
    return count


STEP_KEYWORD_RE = re.compile(
    r"^(?:And|But|When|Then|Given|If|Else|Try|Except|"
    r"Дано|Допустим|Пусть|Когда|Тогда|И|А|Но|Если|Если бы|Иначе|Затем)\b",
    re.IGNORECASE,
)
STEP_SPECIAL_C2 = {"Специальный текст", "Категория шагов"}


def cmd_audit_steps(args, root):
    path = root / STEPS_TPL
    if not path.exists():
        print("Steps template not found: %s" % path)
        return 1
    try:
        text, has_bom = read_utf8_bom(path)
        validate_xml(text, str(path))
    except Exception as e:
        print("XML/BOM ERROR: %s" % e)
        return 1
    rows = parse_steps_rows(text)
    issues = []
    if not has_bom:
        issues.append("нет UTF-8 BOM")
    rows_count = len(rows)
    h_match = re.search(r"(?m)^\t<height>(\d+)</height>", text)
    vg_match = re.search(r"(?m)^\t<vgRows>(\d+)</vgRows>", text)
    height = int(h_match.group(1)) if h_match else None
    vgrows = int(vg_match.group(1)) if vg_match else None
    if height != rows_count:
        issues.append("height=%s != rows=%d" % (height, rows_count))
    if vgrows != rows_count:
        issues.append("vgRows=%s != rows=%d" % (vgrows, rows_count))

    bad_index = 0
    malformed = 0
    dup_steps = 0
    dup_cats = 0
    empty_c1 = 0
    empty_c3 = 0
    param_bad = 0
    keywordless = 0
    noncanonical_c3 = 0
    bad_formats = 0
    semantic_dup_steps = 0
    apostrophe_c3 = 0
    step_set = set()
    cat_set = set()
    step_forms = {}
    param_examples = []
    kw_examples = []
    semantic_examples = []
    apos_examples = []

    for pos, row in enumerate(rows):
        idx = row["index"]
        if idx != pos:
            bad_index += 1
        if idx == 0:
            continue
        vals = row["values"]
        if len(vals) < 4:
            malformed += 1
            continue
        if len(row["formats"]) < 4 or any(f not in ("10", "11", "12", "13") for f in row["formats"][:4]):
            bad_formats += 1
        c1, c2, c3, c4 = vals[0], vals[1], vals[2], vals[3]
        c2t = c2.strip()
        c1t = c1.strip()
        if c2t == "Категория шагов":
            if c1t in cat_set:
                dup_cats += 1
            cat_set.add(c1t)
        else:
            if c1t in step_set:
                dup_steps += 1
            step_set.add(c1t)
            if c1t == "":
                empty_c1 += 1
            if c3.strip() == "":
                empty_c3 += 1
            if c2t not in STEP_SPECIAL_C2 and c1t != "":
                if not STEP_KEYWORD_RE.match(c1t):
                    keywordless += 1
                    if len(kw_examples) < 5:
                        kw_examples.append("idx=%d C1=[%s]" % (idx, c1.splitlines()[0]))
                if not re.match(r"^(?:And|But|When|Then|Given|If|Else|Try|Except|Lets say)\b", c3.strip()):
                    noncanonical_c3 += 1
                form = normalize_step_form(c1)
                if form in step_forms:
                    semantic_dup_steps += 1
                    if len(semantic_examples) < 10:
                        semantic_examples.append("idx=%d duplicate of idx=%d [%s]" % (idx, step_forms[form], c1.splitlines()[0]))
                else:
                    step_forms[form] = idx
            if "'" in c3.replace("\r", "").split("\n")[0]:
                apostrophe_c3 += 1
                if len(apos_examples) < 10:
                    apos_examples.append("idx=%d C3=[%s]" % (idx, c3.splitlines()[0]))
            first1 = c1.replace("\r", "").split("\n")[0]
            first3 = c3.replace("\r", "").split("\n")[0]
            p1 = _param_count(first1)
            p3 = _param_count(first3)
            if p1 != p3:
                param_bad += 1
                if len(param_examples) < 5:
                    param_examples.append("idx=%d p1=%d p3=%d C1=[%s] C3=[%s]" % (idx, p1, p3, first1, first3))

    for label, value in (
        ("malformed", malformed), ("нарушена нумерация", bad_index),
        ("дублей шагов", dup_steps), ("дублей категорий", dup_cats),
        ("пустых C1", empty_c1), ("пустых C3", empty_c3),
        ("несовпадение параметров", param_bad),
        ("шагов без Gherkin-ключевого слова", keywordless),
        ("нестандартных C3-ключевых слов", noncanonical_c3),
        ("семантических дублей шагов", semantic_dup_steps),
        ("ASCII-апострофов в C3", apostrophe_c3),
        ("неверных форматов ячеек", bad_formats),
    ):
        if value:
            issues.append("%s: %d" % (label, value))

    print("Steps/en: rows=%d dupSteps=%d dupCats=%d badIdx=%d malformed=%d emptyC1=%d emptyC3=%d paramBad=%d keywordless=%d noncanonicalC3=%d semDup=%d aposC3=%d badFormats=%d height=%s/%d vgRows=%s bom=%s OK=%s" % (
        rows_count, dup_steps, dup_cats, bad_index, malformed, empty_c1, empty_c3, param_bad,
        keywordless, noncanonical_c3, semantic_dup_steps, apostrophe_c3, bad_formats, height, rows_count, vgrows, has_bom,
        not issues))
    for issue in issues:
        print("   ! " + issue)
    for ex in kw_examples:
        print("   KW: " + ex)
    for ex in param_examples:
        print("   PARAM: " + ex)
    for ex in semantic_examples:
        print("   SEM: " + ex)
    for ex in apos_examples:
        print("   APOS: " + ex)
    if args.json:
        Path(args.json).write_text(json.dumps({
            "rows": rows_count, "height": height, "vgrows": vgrows, "bom": has_bom,
            "duplicates_steps": dup_steps, "duplicates_categories": dup_cats,
            "bad_index": bad_index, "malformed": malformed, "empty_c1": empty_c1,
            "empty_c3": empty_c3, "param_bad": param_bad, "keywordless": keywordless,
            "noncanonical_c3": noncanonical_c3, "semantic_duplicates_steps": semantic_dup_steps,
            "apostrophe_c3": apostrophe_c3, "bad_formats": bad_formats,
            "issues": issues,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
    return 1 if issues else 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser():
    parser = argparse.ArgumentParser(
        description="Инструмент локализации Vanessa Automation (Messages и Steps).",
    )
    parser.add_argument("--root", default=None, help="Корень репозитория (по умолчанию вычисляется от файла)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_scan = sub.add_parser("scan-messages", help="Поиск ключей локализации в BSL и сверка с макетами")
    p_scan.add_argument("--no-mcp", action="store_true", help="Не включать описания MCP-инструментов и параметров")
    p_scan.add_argument("--output", "-o", default=None, help="Записать подробный JSON-отчёт")
    p_scan.add_argument("--fail-on-missing", action="store_true", help="Код возврата 2 при отсутствии ключей в макетах")

    p_apply = sub.add_parser("apply-messages", help="Добавление/нормализация строк во всех макетах Messages")
    p_apply.add_argument("--plan", default=None, help="JSON-план missing-ключей (как messages_plan.json)")
    p_apply.add_argument("--no-mcp", action="store_true", help="Не добавлять MCP-описания при сканировании")
    p_apply.add_argument("--languages", default=None, help="Список языков через запятую (по умолчанию все 20)")
    p_apply.add_argument("--translations-dir", default=None, help="Каталог JSONL-кэша переводов <lang>.jsonl")
    p_apply.add_argument("--overrides", default=None, help="JSON-файл переопределений переводов")
    p_apply.add_argument("--no-translate", action="store_true", help="Не обращаться к Google; новые ключи получают Translation not found")
    p_apply.add_argument("--dry-run", action="store_true", help="Только проверить и показать изменения, не записывая файлы")

    p_audit = sub.add_parser("audit-messages", help="Проверка макетов Messages")
    p_audit.add_argument("--languages", default=None, help="Список языков через запятую (по умолчанию все 20)")
    p_audit.add_argument("--json", default=None, help="Записать JSON-отчёт")

    p_steps = sub.add_parser("steps", help="Добавление/исправление строк в Steps/en из JSON-плана")
    p_steps.add_argument("--plan", default=None, help="JSON-план с массивом Rows [{C1,C2,C3,C4}, ...]")
    p_steps.add_argument("--deduplicate", action="store_true",
                         help="Удалить семантические дубли шагов (оставить первый)")
    p_steps.add_argument("--fix-apostrophes", action="store_true",
                         help="Заменить ASCII-апострофы в C3 на ’ (FeatureReader удаляет ASCII-апострофы)")
    p_steps.add_argument("--dry-run", action="store_true", help="Не записывать макет")

    p_audit_steps = sub.add_parser("audit-steps", help="Проверка Steps/en")
    p_audit_steps.add_argument("--json", default=None, help="Записать JSON-отчёт")

    return parser


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
            sys.stderr.reconfigure(encoding="utf-8")
        except Exception:
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.root:
        root = Path(args.root).resolve()
    else:
        root = Path(__file__).resolve().parents[2]
    if not root.exists():
        print("Корень репозитория не найден: %s" % root)
        return 1
    try:
        if args.command == "scan-messages":
            return cmd_scan_messages(args, root)
        if args.command == "apply-messages":
            return cmd_apply_messages(args, root)
        if args.command == "audit-messages":
            return cmd_audit_messages(args, root)
        if args.command == "steps":
            return cmd_steps(args, root)
        if args.command == "audit-steps":
            return cmd_audit_steps(args, root)
    except (ValueError, OSError, KeyError) as e:
        print("ОШИБКА: %s" % e)
        return 1
    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
