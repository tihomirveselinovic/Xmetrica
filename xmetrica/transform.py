"""Data transformations, kept in the project as steps and applied in order when the data are read:
the data file itself is never changed.

Steps (plain dictionaries, documented in docs/project-format.md):
  recode   {"type": "recode", "source": "q1", "target": "q1_group", "rules": [...], "else": "copy"|"missing"}
           rule: {"old": {"value": v} | {"range": [lo, hi]} | {"missing": true}, "new": value or null}
  reverse  {"type": "reverse", "variables": ["q2", "q5"], "min": 1, "max": 5, "suffix": "_r"}
           new = min + max - old; suffix "" changes the variables themselves
  compute  {"type": "compute", "target": "bmi", "expression": "weight / (height / 100) ^ 2"}
  scale    {"type": "scale", "target": "anxiety", "items": [...], "method": "mean"|"sum", "min_items": k}
           mean of the answered items when at least min_items are answered; "sum" = that mean times the
           number of items (a prorated sum, equal to the plain sum when all items are answered)
  scores   {"type": "scores", "targets": ["factor1", ...], "items": [...], "means": [...], "sds": [...],
            "weights": [[one weight per item], ... one list per target]}
           factor scores with the weights of a factor analysis: the sum of weight * (item - mean) / sd, for
           cases that answered all items; the weights are kept in the step, so the scores stay the same
  answers  {"type": "answers", "variables": ["How satisfied ...?"], "targets": ["q1"], "codes": [["Agree (4)", 4], ...],
            "measure": "ordinal"}
           answers given as text become numbers with value labels; an answer without a code (or null) is missing.
           Spaces before, after and doubled inside an answer do not count
  filter   {"type": "filter", "expression": "faculty == 2"}: later steps and all analyses use only the
           cases for which the condition is true (cases where it is missing are left out)
Every step can carry "label" and "measure" for the variable it makes.

Expressions: numbers, "text", variable names (or v("name with spaces")), + - * / ^ (or **), unary -,
== != < <= > >=, and, or, not, parentheses, and the functions abs, sqrt, exp, log (natural), log10,
round(x, digits), min, max, mean, sum (across their arguments, case by case), z (standard scores of a
variable), missing (1 if missing, else 0). A missing value in an operand gives a missing result,
except in missing().

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import ast
import math
import re

import numpy as np
import pandas as pd

from .data import Dataset, Variable
from .i18n import english, tr

STEP_TYPES = ("recode", "reverse", "compute", "scale", "scores", "answers", "filter")
FUNCTIONS = {"abs": 1, "sqrt": 1, "exp": 1, "log": 1, "log10": 1, "round": (1, 2), "min": None, "max": None,
             "mean": None, "sum": None, "z": 1, "missing": 1, "v": 1}
NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class TransformError(Exception):
    pass


# ================================================================== expressions
def parse(expr: str) -> ast.AST:
    """Parse and check an expression; only the documented operators and functions are allowed."""
    text = (expr or "").strip()
    if not text:
        raise TransformError(tr("The expression is empty."))
    text = re.sub(r"(?<![*])\^", "**", text)
    try:
        tree = ast.parse(text, mode="eval").body
    except SyntaxError as e:
        raise TransformError(tr("The expression is not valid: {why}.", why=e.msg)) from None
    _check(tree)
    return tree


_BINOPS = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow)
_CMPOPS = (ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE)


def _check(node):
    if isinstance(node, ast.BinOp):
        if not isinstance(node.op, _BINOPS):
            raise TransformError(tr("Only + - * / and ^ are allowed as arithmetic operators."))
        _check(node.left), _check(node.right)
    elif isinstance(node, ast.UnaryOp):
        if not isinstance(node.op, (ast.USub, ast.UAdd, ast.Not)):
            raise TransformError(tr("Only - and not are allowed before a value."))
        _check(node.operand)
    elif isinstance(node, ast.BoolOp):
        for v in node.values:
            _check(v)
    elif isinstance(node, ast.Compare):
        if not all(isinstance(o, _CMPOPS) for o in node.ops):
            raise TransformError(tr("Only == != < <= > >= are allowed for comparisons."))
        _check(node.left)
        for c in node.comparators:
            _check(c)
    elif isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in FUNCTIONS:
            name = getattr(node.func, "id", "?")
            raise TransformError(tr("Unknown function '{name}'. Available: {functions}.", name=name,
                                    functions=", ".join(f for f in FUNCTIONS if f != "v")))
        if node.keywords:
            raise TransformError(tr("Functions take values only, not name=value."))
        n = FUNCTIONS[node.func.id]
        k = len(node.args)
        if (isinstance(n, int) and k != n) or (isinstance(n, tuple) and not n[0] <= k <= n[1]) or (n is None and k < 1):
            raise TransformError(tr("Wrong number of values for {name}().", name=node.func.id))
        if node.func.id == "v" and not (isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
            raise TransformError(tr('v() takes a variable name in quotes, e.g. v("item 1").'))
        if node.func.id == "round" and k == 2 and not (isinstance(node.args[1], ast.Constant)
                                                       and isinstance(node.args[1].value, int)):
            raise TransformError(tr("The digits of round() must be a whole number."))
        if node.func.id != "v":
            for a in node.args:
                _check(a)
    elif isinstance(node, ast.Name):
        pass
    elif isinstance(node, ast.Constant):
        if not isinstance(node.value, (int, float, str)) or isinstance(node.value, bool):
            raise TransformError(tr("Only numbers and \"text\" are allowed as constants."))
    else:
        raise TransformError(tr("'{part}' is not allowed in an expression.", part=ast.unparse(node)))


def variables_used(expr: str) -> list[str]:
    out = []
    tree = parse(expr)
    funcs = {id(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and node.func.id == "v":
            name = node.args[0].value
        elif isinstance(node, ast.Name) and id(node) not in funcs:
            name = node.id
        else:
            continue
        if name not in out:
            out.append(name)
    return out


def evaluate(expr: str, ds: Dataset) -> pd.Series:
    """The value of an expression for every case (NaN = missing)."""
    tree = parse(expr)
    n = ds.n_cases
    index = ds.frame.index

    def col(name):
        if name not in ds:
            raise TransformError(tr("There is no variable named '{name}'.", name=name))
        v = ds.variable(name)
        s = ds.column(name)
        if v.type == "numeric":
            return s.astype(float)
        return s.astype(object).where(s.notna(), np.nan)

    def miss(*series):
        m = pd.Series(False, index=index)
        for s in series:
            if isinstance(s, pd.Series):
                m |= s.isna()
        return m

    def num(s):
        if isinstance(s, pd.Series):
            if s.dtype == object:
                raise TransformError(tr("Text values cannot be used in arithmetic."))
            return s.astype(float)
        if isinstance(s, str):
            raise TransformError(tr("Text values cannot be used in arithmetic."))
        return pd.Series(float(s), index=index)

    def ev(node):
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name):
            return col(node.id)
        if isinstance(node, ast.BinOp):
            a, b = num(ev(node.left)), num(ev(node.right))
            with np.errstate(all="ignore"):
                if isinstance(node.op, ast.Add):
                    r = a + b
                elif isinstance(node.op, ast.Sub):
                    r = a - b
                elif isinstance(node.op, ast.Mult):
                    r = a * b
                elif isinstance(node.op, ast.Div):
                    r = a / b
                else:
                    r = a ** b
            return r.where(np.isfinite(r))
        if isinstance(node, ast.UnaryOp):
            v = ev(node.operand)
            if isinstance(node.op, ast.Not):
                b = _truth(v, index)
                return (1 - b).where(b.notna())
            v = num(v)
            return -v if isinstance(node.op, ast.USub) else v
        if isinstance(node, ast.BoolOp):
            vals = [_truth(ev(v), index) for v in node.values]
            return _kleene(vals, isinstance(node.op, ast.And))
        if isinstance(node, ast.Compare):
            left = ev(node.left)
            result = pd.Series(1.0, index=index)
            for op, comp in zip(node.ops, node.comparators):
                right = ev(comp)
                m = miss(left, right)
                l, r = _align(left, index), _align(right, index)
                try:
                    if isinstance(op, ast.Eq):
                        c = _equal(l, r)
                    elif isinstance(op, ast.NotEq):
                        c = ~_equal(l, r)
                    else:
                        lf, rf = num(left), num(right)
                        c = {ast.Lt: lf < rf, ast.LtE: lf <= rf, ast.Gt: lf > rf, ast.GtE: lf >= rf}[type(op)]
                except TransformError:
                    raise TransformError(tr("Text can only be compared with == or !=.")) from None
                result = (result * c.astype(float)).where(~(m | result.isna()))
                left = right
            return result
        if isinstance(node, ast.Call):
            f = node.func.id
            if f == "v":
                return col(node.args[0].value)
            if f == "missing":
                v = ev(node.args[0])
                return miss(v).astype(float) if isinstance(v, pd.Series) else pd.Series(0.0, index=index)
            args = [num(ev(a)) for a in node.args]
            with np.errstate(all="ignore"):
                if f in ("abs", "sqrt", "exp", "log", "log10"):
                    r = getattr(np, f)(args[0])
                elif f == "round":
                    d = node.args[1].value if len(node.args) == 2 else 0
                    r = _round_half_away(args[0], d)
                elif f == "z":
                    x = args[0]
                    sd = x.std(ddof=1)
                    r = (x - x.mean()) / sd if sd and np.isfinite(sd) else x * np.nan
                else:
                    m = pd.concat(args, axis=1)
                    r = {"min": m.min(axis=1, skipna=False), "max": m.max(axis=1, skipna=False),
                         "mean": m.mean(axis=1, skipna=False), "sum": m.sum(axis=1, skipna=False, min_count=1)}[f]
            return r.where(np.isfinite(r))
        raise TransformError(tr("Not allowed."))  # pragma: no cover - _check rejects it first

    out = ev(tree)
    if not isinstance(out, pd.Series):
        if isinstance(out, str):
            raise TransformError(tr("The expression gives a text, not a number."))
        out = pd.Series(float(out), index=index)
    if out.dtype == object:
        raise TransformError(tr("The expression gives a text, not a number."))
    return out.astype(float).reindex(range(n)) if len(out) != n else out.astype(float)


def _round_half_away(x, d):
    """Round half away from zero (as most people expect: 2.5 -> 3)."""
    f = 10.0 ** d
    return np.sign(x) * np.floor(np.abs(x) * f + 0.5) / f


def _align(v, index):
    return v if isinstance(v, pd.Series) else pd.Series([v] * len(index), index=index, dtype=object)


def _equal(a: pd.Series, b: pd.Series) -> pd.Series:
    def key(s):
        def k(x):
            if isinstance(x, str):
                try:
                    return float(x)
                except ValueError:
                    return x
            return float(x) if x is not None and not (isinstance(x, float) and math.isnan(x)) else None
        return s.map(k)
    ka, kb = key(a), key(b)
    return pd.Series([x == y and x is not None for x, y in zip(ka, kb)], index=a.index)


def _kleene(vals, is_and):
    """Three-valued logic as in R: FALSE & NA = FALSE, TRUE | NA = TRUE, otherwise NA if a value is NA."""
    m = pd.concat(vals, axis=1)
    decisive = 0.0 if is_and else 1.0
    hit = (m == decisive).any(axis=1)
    anyna = m.isna().any(axis=1)
    out = pd.Series(1.0 - decisive, index=m.index)
    out[anyna] = np.nan
    out[hit] = decisive
    return out


def _truth(v, index) -> pd.Series:
    s = v if isinstance(v, pd.Series) else pd.Series(float(v) if not isinstance(v, str) else np.nan, index=index)
    if s.dtype == object:
        raise TransformError(tr("A text value cannot be used as a condition."))
    s = s.astype(float)
    return (s != 0).astype(float).where(s.notna())


# ================================================================== answers given as text
MOST_ANSWERS = 12          # a text column with more different values holds names or comments, not answers
_NUMBERED = [re.compile(p) for p in (r"^(?P<text>.*\S)\s*[(\[](?P<n>\d{1,3})[)\]]$", r"^[(\[](?P<n>\d{1,3})[)\]]\s*(?P<text>.+)$",
                                     r"^(?P<n>\d{1,3})\s*[-=:.)\u2013]\s*(?P<text>\D.*)$", r"^(?P<n>\d{1,3})(?P<text>)$")]


def answer_text(v) -> str:
    return " ".join(str(v).split())


def answer_number(text: str) -> tuple[int | None, str]:
    """'Agree (4)' -> (4, 'Agree'); (None, text) when the answer has no number of its own."""
    for p in _NUMBERED:
        m = p.match(text)
        if m:
            return int(m["n"]), m["text"].strip()
    return None, text


def answers_of(ds: Dataset, names: list[str]) -> list[str]:
    """The different answers of these variables: by their number when they have one, otherwise in the order of the data."""
    seen = dict.fromkeys(t for n in names for t in ds.column(n).dropna().map(answer_text) if t)
    if all(answer_number(t)[0] is not None for t in seen):
        return sorted(seen, key=lambda t: (answer_number(t)[0], t))
    return list(seen)


def answer_groups(ds: Dataset) -> list[list[str]]:
    """Text variables that look like answers of a questionnaire, those with the same answers together. The groups
    whose answers all have a number come first, then the larger ones."""
    groups: list[tuple[set, list[str]]] = []
    for v in ds.variables:
        if v.type == "numeric":
            continue
        found = set(answers_of(ds, [v.name]))
        numbered = bool(found) and all(answer_number(t)[0] is not None for t in found)
        if not 2 <= len(found) <= MOST_ANSWERS and not numbered or len(found) > MOST_ANSWERS:
            continue
        touching = [g for g in groups if g[0] & found]
        texts, names = set(found), [v.name]
        for g in touching:
            texts, names = texts | g[0], g[1] + names
            groups.remove(g)
        if len(texts) > MOST_ANSWERS:            # they only share an answer such as "other"
            groups += touching + [(found, [v.name])]
        else:
            groups.append((texts, names))
    order = {n: i for i, n in enumerate(ds.names)}
    out = [(all(answer_number(t)[0] is not None for t in texts), sorted(names, key=order.get)) for texts, names in groups]
    return [names for _num, names in sorted(out, key=lambda g: (not g[0], -len(g[1])))]


def likely_answers(ds: Dataset, every: bool = False) -> list[str]:
    """The group to offer unasked (or all such groups together): answers with numbers, or at least two questions with the same three or more answers.
    Variables that a step already turned into numbers are not offered again."""
    done = {n for st in ds.source.get("steps") or [] if st.get("type") == "answers" for n in st["variables"]}
    out = []
    for names in answer_groups(ds):
        names = [n for n in names if n not in done]
        texts = answers_of(ds, names)
        if names and (all(answer_number(t)[0] is not None for t in texts) or (len(names) > 1 and len(texts) > 2)):
            if not every:
                return names
            out += names
    return out


# ================================================================== steps
def check_step(step: dict, ds: Dataset) -> None:
    """Raise TransformError if the step cannot be applied to this data set."""
    t = step.get("type")
    if t not in STEP_TYPES:
        raise TransformError(tr("Unknown transformation '{name}'.", name=t))
    if t in ("recode", "compute", "scale"):
        target = str(step.get("target", "")).strip()
        if not target:
            raise TransformError(tr("Give a name for the new variable."))
        if not NAME_RE.match(target):
            raise TransformError(tr("'{name}' is not a valid variable name (letters, digits and _; starting with a letter).",
                                    name=target))
        if t != "recode" or target != step.get("source"):
            if target in ds and not step.get("replace"):
                raise TransformError(tr("A variable named '{name}' already exists.", name=target))
    if t == "recode":
        if step.get("source") not in ds:
            raise TransformError(tr("There is no variable named '{name}'.", name=step.get("source")))
        if not step.get("rules"):
            raise TransformError(tr("Give at least one rule (old value -> new value)."))
        for r in step["rules"]:
            old = r.get("old", {})
            if not any(k in old for k in ("value", "range", "missing")):
                raise TransformError(tr("Each rule needs an old value, a range or 'missing'."))
            if "range" in old:
                lo, hi = old["range"]
                if lo is not None and hi is not None and float(lo) > float(hi):
                    raise TransformError(tr("The range {low} to {high} is empty.", low=lo, high=hi))
            if r.get("new") is not None and not isinstance(r["new"], (int, float)):
                raise TransformError(tr("New values must be numbers (or missing)."))
        if step.get("else", "copy") not in ("copy", "missing"):
            raise TransformError(tr("Other values must be copied or set to missing."))
    elif t == "reverse":
        names = step.get("variables") or []
        if not names:
            raise TransformError(tr("Choose the variables to reverse."))
        for n in names:
            if n not in ds:
                raise TransformError(tr("There is no variable named '{name}'.", name=n))
            if ds.variable(n).type != "numeric":
                raise TransformError(tr("'{name}' is not numeric.", name=n))
        lo, hi = step.get("min"), step.get("max")
        if lo is None or hi is None or float(lo) >= float(hi):
            raise TransformError(tr("Give the lowest and the highest possible value of the scale (e.g. 1 and 5)."))
        suffix = step.get("suffix", "_r")
        if suffix:
            for n in names:
                if n + suffix in ds:
                    raise TransformError(tr("A variable named '{name}' already exists.", name=n + suffix))
                if not NAME_RE.match(n + suffix):
                    raise TransformError(tr("'{name}' is not a valid variable name (letters, digits and _; starting with a letter).",
                                            name=n + suffix))
    elif t == "compute":
        for n in variables_used(step.get("expression", "")):
            if n not in ds:
                raise TransformError(tr("There is no variable named '{name}'.", name=n))
    elif t == "scale":
        items = step.get("items") or []
        if len(items) < 2:
            raise TransformError(tr("Choose at least two items."))
        for n in items:
            if n not in ds:
                raise TransformError(tr("There is no variable named '{name}'.", name=n))
            if ds.variable(n).type != "numeric":
                raise TransformError(tr("'{name}' is not numeric.", name=n))
        if step.get("method", "mean") not in ("mean", "sum"):
            raise TransformError(tr("The score is the mean or the sum of the items."))
        k = int(step.get("min_items", len(items)))
        if not 1 <= k <= len(items):
            raise TransformError(tr("The minimum number of answered items must be between 1 and {n}.", n=len(items)))
    elif t == "scores":
        targets, items, weights = step.get("targets") or [], step.get("items") or [], step.get("weights") or []
        for target in targets:
            if not NAME_RE.match(str(target)):
                raise TransformError(tr("'{name}' is not a valid variable name (letters, digits and _; starting with a letter).",
                                    name=target))
            if target in ds:
                raise TransformError(tr("A variable named '{name}' already exists.", name=target))
        if not targets or len(set(targets)) != len(targets):
            raise TransformError(tr("Give each score its own name."))
        for n in items:
            if n not in ds:
                raise TransformError(tr("There is no variable named '{name}'.", name=n))
            if ds.variable(n).type != "numeric":
                raise TransformError(tr("'{name}' is not numeric.", name=n))
        k = len(items)
        try:
            fits = (k > 0 and len(step["means"]) == k and len(step["sds"]) == k and len(weights) == len(targets)
                    and all(len(w) == k for w in weights) and all(float(s) > 0 for s in step["sds"])
                    and all(math.isfinite(float(x)) for w in [step["means"], *weights] for x in w))
        except (KeyError, TypeError, ValueError):
            fits = False
        if not fits:
            raise TransformError(tr("The weights of the factor scores do not fit the items."))
    elif t == "answers":
        names, targets = step.get("variables") or [], step.get("targets") or []
        if not names:
            raise TransformError(tr("Choose at least one variable."))
        if len(names) != len(targets) or len(set(targets)) != len(targets):
            raise TransformError(tr("Give each new variable its own name."))
        for n, target in zip(names, targets):
            if n not in ds:
                raise TransformError(tr("There is no variable named '{name}'.", name=n))
            if not NAME_RE.match(str(target)):
                raise TransformError(tr("'{name}' is not a valid variable name (letters, digits and _; starting with a letter).",
                                        name=target))
            if target in ds:
                raise TransformError(tr("A variable named '{name}' already exists.", name=target))
        numbers = [c[1] for c in step.get("codes") or [] if c[1] is not None]
        if not numbers:
            raise TransformError(tr("Give a number for each answer."))
        if not all(isinstance(x, (int, float)) and math.isfinite(x) for x in numbers):
            raise TransformError(tr("New values must be numbers (or missing)."))
    elif t == "filter":
        for n in variables_used(step.get("expression", "")):
            if n not in ds:
                raise TransformError(tr("There is no variable named '{name}'.", name=n))


def apply_step(step: dict, ds: Dataset) -> Dataset:
    """A new data set with the step applied."""
    check_step(step, ds)
    t = step["type"]
    frame = ds.frame.copy()
    variables = [Variable.from_dict(v.to_dict()) for v in ds.variables]
    source = dict(ds.source)

    def put(name, values, template: Variable | None = None, measure="scale"):
        meta = Variable(name=name, type="numeric", measure=step.get("measure") or
                        (template.measure if template else measure),
                        label=step.get("label") or (template.label if template else ""))
        if template:
            meta.value_labels = dict(template.value_labels)
        frame[name] = values.astype(float).to_numpy()
        for i, v in enumerate(variables):
            if v.name == name:
                variables[i] = meta
                return
        variables.append(meta)

    if t == "recode":
        src = step["source"]
        s = ds.column(src)
        x = pd.to_numeric(s, errors="coerce") if ds.variable(src).type == "numeric" else s
        out = pd.Series(np.nan, index=frame.index) if step.get("else", "copy") == "missing" else \
            pd.to_numeric(s, errors="coerce").astype(float)
        done = pd.Series(False, index=frame.index)
        for r in step["rules"]:
            old = r["old"]
            if "missing" in old:
                hit = s.isna()
            elif "value" in old:
                hit = _equal(_align(x, frame.index), _align(old["value"], frame.index)) & s.notna()
            else:
                lo, hi = old["range"]
                xf = pd.to_numeric(x, errors="coerce")
                hit = xf.notna()
                if lo is not None:
                    hit &= xf >= float(lo)
                if hi is not None:
                    hit &= xf <= float(hi)
            hit &= ~done
            out[hit] = np.nan if r.get("new") is None else float(r["new"])
            done |= hit
        template = ds.variable(src) if step["target"] == src else None
        if template is not None:
            template = Variable.from_dict(template.to_dict())
            template.missing_values = []
            template.type = "numeric"
            template.value_labels = {}
        put(step["target"], out, template, measure=ds.variable(src).measure)
    elif t == "reverse":
        lo, hi = float(step["min"]), float(step["max"])
        for n in step["variables"]:
            target = n + step.get("suffix", "_r")
            tmpl = Variable.from_dict(ds.variable(n).to_dict())
            tmpl.missing_values = []
            tmpl.value_labels = {}
            if tmpl.label:
                tmpl.label = tmpl.label + " (reversed)"
            put(target, lo + hi - ds.numeric_column(n), tmpl)
    elif t == "compute":
        put(step["target"], evaluate(step["expression"], ds), measure="scale")
    elif t == "scale":
        items = pd.DataFrame({n: ds.numeric_column(n) for n in step["items"]})
        answered = items.notna().sum(axis=1)
        mean = items.mean(axis=1, skipna=True).where(answered >= int(step.get("min_items", len(step["items"]))))
        val = mean if step.get("method", "mean") == "mean" else mean * len(step["items"])
        put(step["target"], val, measure="scale")
    elif t == "scores":
        labels = step.get("labels") or []
        z = [(ds.numeric_column(n) - float(m)) / float(s) for n, m, s in zip(step["items"], step["means"], step["sds"])]
        for i, (target, w) in enumerate(zip(step["targets"], step["weights"])):
            put(target, sum(float(b) * x for b, x in zip(w, z)), measure="scale")
            variables[-1].label = labels[i] if i < len(labels) else ""
    elif t == "answers":
        codes = {answer_text(a): float(x) for a, x in step["codes"] if x is not None}
        labels: dict = {}
        for a, x in step["codes"]:                      # the first text of a number is its label
            text = answer_number(answer_text(a))
            if x is not None and (text[1] if text[0] == x else answer_text(a)):
                labels.setdefault(int(x) if float(x).is_integer() else x, text[1] if text[0] == x else answer_text(a))
        for n, target in zip(step["variables"], step["targets"]):
            values = ds.column(n).map(lambda v: np.nan if pd.isna(v) else codes.get(answer_text(v), np.nan))
            frame[target] = values.astype(float).to_numpy()
            variables.append(Variable(name=target, measure=step.get("measure", "ordinal"), label=ds.variable(n).label or n,
                                      value_labels=dict(labels)))
    elif t == "filter":
        keep = evaluate(step["expression"], ds)
        mask = (keep.fillna(0) != 0).to_numpy()
        frame = frame[mask].reset_index(drop=True)
        filters = list(source.get("filters", [])) + [step["expression"]]
        source["filters"] = filters
    out = Dataset(frame, variables, source)
    return out


def apply_steps(steps: list[dict], ds: Dataset) -> Dataset:
    for i, st in enumerate(steps, 1):
        try:
            ds = apply_step(st, ds)
        except TransformError as e:
            raise TransformError(tr("Transformation {number} ({step}): {why}", number=i, step=describe(st), why=e)) from None
    ds.source["steps"] = [dict(s) for s in steps]
    return ds


def describe(step: dict, tr=tr) -> str:
    """The step in words, in the language of the program; scripts pass i18n.english."""
    t = step.get("type")
    if t == "recode":
        if step.get("target") == step.get("source"):
            return tr("Recode {name}", name=step.get("source"))
        return tr("Recode {name} into {new}", name=step.get("source"), new=step.get("target"))
    if t == "reverse":
        what = {"names": ", ".join(step.get("variables", [])), "low": step.get("min"), "high": step.get("max")}
        if step.get("suffix", "_r"):
            return tr("Reverse {names} ({low}-{high}) into *{ending}", ending=step.get("suffix", "_r"), **what)
        return tr("Reverse {names} ({low}-{high})", **what)
    if t == "compute":
        return tr("Compute {name} = {formula}", name=step.get("target"), formula=step.get("expression"))
    if t == "scale":
        k = len(step.get("items", []))
        what = {"name": step.get("target"), "k": k, "least": step.get("min_items", k)}
        if step.get("method", "mean") == "sum":
            return tr("Scale score {name} = sum of {k} items (at least {least} answered)", **what)
        return tr("Scale score {name} = mean of {k} items (at least {least} answered)", **what)
    if t == "scores":
        return tr("Factor scores {names} from {k} items", names=", ".join(step.get("targets", [])),
                  k=len(step.get("items", [])))
    if t == "answers":
        names = step.get("targets", [])
        return tr("Text answers as numbers: {names}", names=", ".join(names[:4]) + (" ..." if len(names) > 4 else ""))
    if t == "filter":
        return tr("Select cases: {condition}", condition=step.get("expression"))
    return str(t)


def cronbach_alpha(ds: Dataset, items: list[str]) -> tuple[float | None, int]:
    """Cronbach's alpha of the items on the cases that answered all of them, and that number of cases."""
    m = pd.DataFrame({n: ds.numeric_column(n) for n in items}).dropna()
    k, n = m.shape[1], m.shape[0]
    if k < 2 or n < 2:
        return None, n
    total = m.sum(axis=1).var(ddof=1)
    if not total:
        return None, n
    return float(k / (k - 1) * (1 - m.var(ddof=1).sum() / total)), n


# ================================================================== scripts
def _rname(name):
    return name if NAME_RE.match(name) and "." not in name[:1] else f"`{name}`"


def to_r(expr: str) -> str:
    """The expression as R code evaluated with(data, ...); missing values propagate as in Xmetrica."""
    tree = parse(expr)
    funcs = {id(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)}

    def r(node):
        if isinstance(node, ast.Constant):
            return f'"{node.value}"' if isinstance(node.value, str) else repr(node.value)
        if isinstance(node, ast.Name) and id(node) not in funcs:
            return _rname(node.id)
        if isinstance(node, ast.BinOp):
            op = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.Pow: "^"}[type(node.op)]
            return f"({r(node.left)} {op} {r(node.right)})"
        if isinstance(node, ast.UnaryOp):
            return f"(!{r(node.operand)})" if isinstance(node.op, ast.Not) else f"(-{r(node.operand)})" \
                if isinstance(node.op, ast.USub) else r(node.operand)
        if isinstance(node, ast.BoolOp):
            op = " & " if isinstance(node.op, ast.And) else " | "
            return "(" + op.join(r(v) for v in node.values) + ")"
        if isinstance(node, ast.Compare):
            parts, left = [], node.left
            for op, comp in zip(node.ops, node.comparators):
                o = {ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">="}[type(op)]
                parts.append(f"({r(left)} {o} {r(comp)})")
                left = comp
            return "(" + " & ".join(parts) + ")"
        if isinstance(node, ast.Call):
            f, a = node.func.id, node.args
            if f == "v":
                return _rname(a[0].value)
            if f == "missing":
                return f"as.numeric(is.na({r(a[0])}))"
            if f == "round":
                d = a[1].value if len(a) == 2 else 0
                return f"(sign({r(a[0])}) * floor(abs({r(a[0])}) * 10^{d} + 0.5) / 10^{d})"
            if f == "z":
                return f"((({r(a[0])}) - mean({r(a[0])}, na.rm = TRUE)) / sd({r(a[0])}, na.rm = TRUE))"
            if f in ("min", "max"):
                return f"p{f}({', '.join(r(x) for x in a)})"
            if f in ("mean", "sum"):
                return f"row{f.capitalize()}s(cbind({', '.join(r(x) for x in a)}))"
            return f"{f}({r(a[0])})"
        raise TransformError(tr("Not allowed."))  # pragma: no cover
    return r(tree)


def to_python(expr: str) -> str:
    """The expression as pandas code on the DataFrame `data` (uses the helpers of python_helpers())."""
    tree = parse(expr)
    funcs = {id(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)}

    def p(node):
        if isinstance(node, ast.Constant):
            return repr(node.value)
        if isinstance(node, ast.Name) and id(node) not in funcs:
            return f"data[{node.id!r}]"
        if isinstance(node, ast.BinOp):
            op = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.Pow: "**"}[type(node.op)]
            return f"({p(node.left)} {op} {p(node.right)})"
        if isinstance(node, ast.UnaryOp):
            if isinstance(node.op, ast.Not):
                return f"_not({p(node.operand)})"
            return f"(-{p(node.operand)})" if isinstance(node.op, ast.USub) else p(node.operand)
        if isinstance(node, ast.BoolOp):
            f = "_and" if isinstance(node.op, ast.And) else "_or"
            return f"{f}({', '.join(p(v) for v in node.values)})"
        if isinstance(node, ast.Compare):
            parts, left = [], node.left
            for op, comp in zip(node.ops, node.comparators):
                o = {ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">="}[type(op)]
                parts.append(f"_cmp({p(left)}, {o!r}, {p(comp)})")
                left = comp
            return parts[0] if len(parts) == 1 else f"_and({', '.join(parts)})"
        if isinstance(node, ast.Call):
            f, a = node.func.id, node.args
            if f == "v":
                return f"data[{a[0].value!r}]"
            if f == "missing":
                return f"{p(a[0])}.isna().astype(float)"
            if f == "round":
                d = a[1].value if len(a) == 2 else 0
                return f"_round({p(a[0])}, {d})"
            if f == "z":
                return f"(({p(a[0])} - {p(a[0])}.mean()) / {p(a[0])}.std(ddof=1))"
            if f in ("min", "max", "mean", "sum"):
                extra = ", min_count=1" if f == "sum" else ""
                return f"pd.concat([{', '.join(p(x) for x in a)}], axis=1).{f}(axis=1, skipna=False{extra})"
            return f"np.{f}({p(a[0])})"
        raise TransformError(tr("Not allowed."))  # pragma: no cover
    return p(tree)


PY_HELPERS = '''def _num(x):
    return x if isinstance(x, pd.Series) else pd.Series(x, index=data.index)


def _cmp(a, op, b):
    """A comparison that is missing when a value is missing (as in R and Xmetrica)."""
    a, b = _num(a), _num(b)
    m = a.isna() | b.isna()
    try:
        fa, fb = pd.to_numeric(a), pd.to_numeric(b)
    except (ValueError, TypeError):
        fa, fb = a.astype(str), b.astype(str)
    r = {"==": fa == fb, "!=": fa != fb, "<": fa < fb, "<=": fa <= fb, ">": fa > fb, ">=": fa >= fb}[op]
    return r.astype(float).where(~m)


def _logic(xs, decisive):
    """Three-valued logic as in R: FALSE & NA = FALSE, TRUE | NA = TRUE, otherwise NA if a value is NA."""
    m = pd.concat([(x != 0).astype(float).where(x.notna()) for x in xs], axis=1)
    out = pd.Series(1.0 - decisive, index=m.index)
    out[m.isna().any(axis=1)] = np.nan
    out[(m == decisive).any(axis=1)] = decisive
    return out


def _and(*xs):
    return _logic(xs, 0.0)


def _or(*xs):
    return _logic(xs, 1.0)


def _not(x):
    return (1 - (x != 0).astype(float)).where(x.notna())


def _round(x, d):
    return np.sign(x) * np.floor(np.abs(x) * 10.0 ** d + 0.5) / 10.0 ** d
'''


def made_by(step: dict) -> list[str]:
    """Names of the variables a step makes."""
    t = step.get("type")
    if t == "reverse":
        return [n + step.get("suffix", "_r") for n in step.get("variables", [])]
    if t in ("recode", "compute", "scale"):
        return [step.get("target")]
    if t in ("scores", "answers"):
        return list(step.get("targets", []))
    return []


def uses(step: dict) -> list[str]:
    """Names of the variables a step reads."""
    t = step.get("type")
    if t == "recode":
        return [step["source"]]
    if t in ("reverse", "answers"):
        return list(step.get("variables", []))
    if t in ("scale", "scores"):
        return list(step.get("items", []))
    if t in ("compute", "filter"):
        return variables_used(step.get("expression", ""))
    return []


def _floats(xs) -> str:
    return "[" + ", ".join(repr(float(x)) for x in xs) + "]"


def _rnum(xs) -> str:
    return "c(" + ", ".join(repr(float(x)) for x in xs) + ")"


def script_r(steps: list[dict]) -> list[str]:
    out = []
    for i, st in enumerate(steps, 1):
        out.append(f"# transformation {i}: {describe(st, english)}")
        t = st["type"]
        if t == "recode":
            src, tgt = st["source"], st["target"]
            x = f"data[[\"{src}\"]]"
            init = "NA_real_" if st.get("else", "copy") == "missing" else f"suppressWarnings(as.numeric({x}))"
            out.append(f"new <- rep({init}, length.out = nrow(data)); done <- rep(FALSE, nrow(data))")
            for r in st["rules"]:
                old = r["old"]
                if "missing" in old:
                    cond = f"is.na({x})"
                elif "value" in old:
                    v = old["value"]
                    cond = f"!is.na({x}) & {x} == {repr(v) if not isinstance(v, str) else chr(34) + v + chr(34)}"
                else:
                    lo, hi = old["range"]
                    xn = f"suppressWarnings(as.numeric({x}))"
                    cond = f"!is.na({xn})" + (f" & {xn} >= {lo}" if lo is not None else "") + \
                        (f" & {xn} <= {hi}" if hi is not None else "")
                newv = "NA" if r.get("new") is None else repr(r["new"])
                out.append(f"hit <- ({cond}) & !done; new[hit] <- {newv}; done <- done | hit")
            out.append(f"data[[\"{tgt}\"]] <- new")
        elif t == "reverse":
            for n in st["variables"]:
                out.append(f"data[[\"{n + st.get('suffix', '_r')}\"]] <- {st['min']} + {st['max']} - data[[\"{n}\"]]")
        elif t == "compute":
            out.append(f"new <- as.numeric(with(data, {to_r(st['expression'])})); new[!is.finite(new)] <- NA")
            out.append(f"data[[\"{st['target']}\"]] <- new")
        elif t == "scale":
            items = ", ".join(f'"{n}"' for n in st["items"])
            k = st.get("min_items", len(st["items"]))
            out.append(f"items <- data[, c({items})]")
            score = "rowMeans(items, na.rm = TRUE)" + ("" if st.get("method", "mean") == "mean"
                                                        else f" * {len(st['items'])}")
            out.append(f"data[[\"{st['target']}\"]] <- ifelse(rowSums(!is.na(items)) >= {k}, {score}, NA)")
        elif t == "scores":
            out.append("items <- data[, c(" + ", ".join(f'"{n}"' for n in st["items"]) + ")]")
            out.append(f"z <- scale(items, center = {_rnum(st['means'])}, scale = {_rnum(st['sds'])})")
            for target, w in zip(st["targets"], st["weights"]):
                out.append(f"data[[\"{target}\"]] <- as.numeric(z %*% {_rnum(w)})")
        elif t == "answers":
            used = [(answer_text(a), x) for a, x in st["codes"] if x is not None]
            q = lambda s: '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'  # noqa: E731
            out.append("answers <- c(" + ", ".join(q(a) for a, _ in used) + ")")
            out.append("codes <- c(" + ", ".join(repr(x) for _, x in used) + ")")
            for n, target in zip(st["variables"], st["targets"]):
                out.append(f'data[["{target}"]] <- codes[match(gsub("[[:space:]]+", " ", trimws(data[[{q(n)}]])), answers)]')
        elif t == "filter":
            out.append(f"keep <- with(data, {to_r(st['expression'])})")
            out.append("data <- data[!is.na(keep) & keep != 0, , drop = FALSE]")
    return out


def script_python(steps: list[dict]) -> list[str]:
    out = []
    if any(st["type"] in ("compute", "filter") for st in steps):
        out += PY_HELPERS.splitlines() + ["", ""]
    for i, st in enumerate(steps, 1):
        out.append(f"# transformation {i}: {describe(st, english)}")
        t = st["type"]
        if t == "recode":
            src, tgt = st["source"], st["target"]
            x = f"data[{src!r}]"
            init = "pd.Series(np.nan, index=data.index)" if st.get("else", "copy") == "missing" else \
                f"pd.to_numeric({x}, errors='coerce').astype(float)"
            out.append(f"new = {init}")
            out.append("done = pd.Series(False, index=data.index)")
            for r in st["rules"]:
                old = r["old"]
                if "missing" in old:
                    cond = f"{x}.isna()"
                elif "value" in old:
                    cond = f"({x} == {old['value']!r})"
                else:
                    lo, hi = old["range"]
                    xn = f"pd.to_numeric({x}, errors='coerce')"
                    cond = f"{xn}.notna()" + (f" & ({xn} >= {lo!r})" if lo is not None else "") + \
                        (f" & ({xn} <= {hi!r})" if hi is not None else "")
                newv = "np.nan" if r.get("new") is None else repr(float(r["new"]))
                out.append(f"hit = ({cond}) & ~done")
                out.append(f"new[hit] = {newv}")
                out.append("done |= hit")
            out.append(f"data[{tgt!r}] = new")
        elif t == "reverse":
            for n in st["variables"]:
                out.append(f"data[{n + st.get('suffix', '_r')!r}] = {st['min']!r} + {st['max']!r} - data[{n!r}]")
        elif t == "compute":
            out.append(f"data[{st['target']!r}] = ({to_python(st['expression'])}).astype(float)"
                       ".replace([np.inf, -np.inf], np.nan)")
        elif t == "scale":
            k = st.get("min_items", len(st["items"]))
            out.append(f"items = data[{list(st['items'])!r}].apply(pd.to_numeric, errors='coerce')")
            mult = "" if st.get("method", "mean") == "mean" else f" * {len(st['items'])}"
            out.append(f"data[{st['target']!r}] = (items.mean(axis=1){mult}).where(items.notna().sum(axis=1) >= {k})")
        elif t == "scores":
            out.append(f"z = (data[{list(st['items'])!r}].apply(pd.to_numeric, errors='coerce') - {_floats(st['means'])}) / "
                       f"{_floats(st['sds'])}")
            for target, w in zip(st["targets"], st["weights"]):
                out.append(f"data[{target!r}] = (z * {_floats(w)}).sum(axis=1, skipna=False)")
        elif t == "answers":
            out.append(f"codes = {({answer_text(a): float(x) for a, x in st['codes'] if x is not None})!r}")
            for n, target in zip(st["variables"], st["targets"]):
                out.append(f"data[{target!r}] = data[{n!r}].map(lambda v: codes.get(' '.join(str(v).split()), np.nan))")
        elif t == "filter":
            out.append(f"keep = {to_python(st['expression'])}")
            out.append("data = data[keep.fillna(0) != 0].reset_index(drop=True)")
    return out
