"""Read numbers out of SVG charts and chart scripts, so a chart is more than a blank space."""
import json
import re

NUM = re.compile(r"^[\s$€£₹~<>+]*(-?\d[\d,]*(?:\.\d+)?)\s*([%kKmMbB]?)[^\d]{0,12}$")
SCALE = {"k": 1e3, "m": 1e6, "b": 1e9}


def number(text: str) -> float | None:
    m = NUM.match(text.replace("−", "-"))
    return float(m[1].replace(",", "")) * SCALE.get(m[2].lower(), 1) if m else None


def fmt(v) -> str:
    if v is None:
        return ""
    if isinstance(v, dict):
        v = v.get("value", v.get("y", v))
    if isinstance(v, (list, tuple)):
        return ", ".join(fmt(x) for x in v)
    return f"{v:.4g}" if isinstance(v, float) and v != int(v) else str(int(v) if isinstance(v, float) else v)


def series_table(labels: list, series: list[dict]) -> str:
    rows = [" | ".join(["", *[str(s["name"]) for s in series]]).strip()]
    for i in range(max([len(labels), *[len(s["data"] or []) for s in series]])):
        cells = [fmt(s["data"][i]) if i < len(s["data"] or []) else "" for s in series]
        rows.append(" | ".join([str(labels[i]) if i < len(labels) else str(i + 1), *cells]))
    return "\n".join(rows)


def _f(node, name, default=0.0) -> float:
    m = re.match(r"\s*(-?[\d.]+)", str(node.get(name, "")))
    return float(m[1]) if m else default


def _offset(node) -> tuple[float, float]:
    x = y = 0.0
    while node is not None and node.name != "[document]":
        if m := re.search(r"translate\(\s*(-?[\d.]+)(?:[\s,]+(-?[\d.]+))?", str(node.get("transform", ""))):
            x, y = x + float(m[1]), y + float(m[2] or 0)
        if node.name == "svg":
            break
        node = node.parent
    return x, y


def _points(node) -> list[tuple[float, float]]:
    if node.name == "polyline":
        n = [float(v) for v in re.findall(r"-?[\d.]+", node.get("points", ""))]
        return list(zip(n[::2], n[1::2]))
    pts = []
    for cmd, args in re.findall(r"([MLC])([^A-Za-z]*)", node.get("d", "")):
        n = [float(v) for v in re.findall(r"-?\d*\.?\d+", args)]
        step = 6 if cmd == "C" else 2
        pts += [(n[i + step - 2], n[i + step - 1]) for i in range(0, len(n) - step + 1, step)]
    return pts


def read_svg(svg) -> str:
    """Return the chart as text: exact values when the page states them, otherwise values read off the axis."""
    texts = []
    for t in svg.find_all("text"):
        s = re.sub(r"\s+", " ", t.get_text(" ")).strip()
        if s:
            dx, dy = _offset(t)
            spot = t if t.has_attr("x") or t.has_attr("y") else (t.find("tspan") or t)
            texts.append((_f(spot, "x") + dx, _f(spot, "y") + dy, s))
    head = [n.get_text(" ", strip=True) for n in svg.find_all(["title", "desc"], recursive=False)]
    if svg.get("aria-label"):
        head.insert(0, svg["aria-label"])

    stated = []
    for n in svg.find_all(["rect", "circle", "path", "polyline", "line", "g", "ellipse", "polygon"]):
        tip = n.find("title", recursive=False)
        label = (tip.get_text(" ", strip=True) if tip else "") or (n.get("aria-label") or "")
        data = {k[5:]: v for k, v in n.attrs.items() if k.startswith("data-") and not k.startswith("data-ff") and re.search(
            r"val|label|name|cat|count|amount|year|month|series|x$|y$", k)}
        if label or any(re.search(r"\d", str(v)) for v in data.values()):
            stated.append(label or ", ".join(f"{k}: {v}" for k, v in data.items()))
    if len(stated) >= 2:
        return "\n".join([*head, *dict.fromkeys(stated), *([] if head else [t[2] for t in texts][:3])])

    read = _read_axis(svg, texts)
    used = [t[2] for t in texts]
    return "\n".join([*dict.fromkeys(head), *([read] if read else []),
                      *([f"Text on the chart: {'; '.join(used)}"] if used else [])])


def _read_axis(svg, texts) -> str:
    nums = [(x, y, number(s), s) for x, y, s in texts if number(s) is not None]
    best = []
    for x0, *_ in nums:  # y-axis ticks share an x position and climb evenly
        col = sorted({(y, v) for x, y, v, _ in nums if abs(x - x0) < 4})
        if len(col) > len(best) and len({v for _, v in col}) == len(col):
            best = col
    if len(best) < 2:
        return ""
    (y1, v1), (y2, v2) = best[0], best[-1]
    if y1 == y2 or v1 == v2 or any(
            abs(v1 + (y - y1) * (v2 - v1) / (y2 - y1) - v) > abs(v2 - v1) * 0.04 for y, v in best):
        return ""

    ticks_y = {y for y, _ in best}
    rows: dict[float, list] = {}
    for x, y, s in texts:
        if y not in ticks_y:
            rows.setdefault(round(y / 3), []).append((x, s))
    cats = max((r for k, r in rows.items() if k * 3 >= max(ticks_y) - 6), key=len, default=[])

    marks: dict[str, list] = {}
    bars = []
    for r in svg.find_all("rect"):
        dx, dy = _offset(r)
        bars.append((_f(r, "x") + dx + _f(r, "width") / 2, _f(r, "y") + dy, _f(r, "height"),
                     r.get("fill") or " ".join(r.get("class", [])) or "value"))
    if bars:
        bases = [round(y + h) for _, y, h, _ in bars]
        base = max(set(bases), key=bases.count)
        for x, y, h, fill in bars:
            if abs(y + h - base) <= 2 and h > 0 and not (len(bars) > 1 and _is_backdrop(svg, h, bars)):
                marks.setdefault(fill, []).append((x, y))
        marks = {k: v for k, v in marks.items() if v}
    if sum(map(len, marks.values())) < 2:
        marks = {}
        for n in svg.find_all(["polyline", "path"]):
            pts = _points(n)
            if len(pts) >= 3 and (n.get("fill") in ("none", "transparent") or n.name == "polyline"):
                dx, dy = _offset(n)
                marks[n.get("stroke") or f"line {len(marks) + 1}"] = [(x + dx, y + dy) for x, y in pts]
        if not marks:
            for c in svg.find_all("circle"):
                dx, dy = _offset(c)
                marks.setdefault(c.get("fill") or "points", []).append((_f(c, "cx") + dx, _f(c, "cy") + dy))
    if not marks or not cats:
        return ""

    tick_half = 4  # tick labels sit a few pixels below their gridline
    lines = [ln for ln in svg.find_all("line") if _f(ln, "y1") == _f(ln, "y2")]
    offsets = [min((abs(_f(ln, "y1") + _offset(ln)[1] - y) for ln in lines), default=99) for y, _ in best]
    shift = sorted(offsets)[len(offsets) // 2] if offsets else 99
    shift = shift if shift <= 8 else (0 if any("baseline" in str(t.attrs) for t in svg.find_all("text")) else tick_half)

    names = _legend(svg, texts, marks)
    out = ["Values read from the chart's axis (approximate):"]
    for x_cat, cat in sorted(cats):
        cells = []
        for fill, pts in marks.items():
            x, y = min(pts, key=lambda p: abs(p[0] - x_cat))
            v = v1 + (y + shift - y1) * (v2 - v1) / (y2 - y1)
            cells.append(f"{names[fill]}: {v:.3g}" if len(marks) > 1 else f"{v:.3g}")
        out.append(f"{cat} | " + " | ".join(cells))
    return "\n".join(out)


def _is_backdrop(svg, h, bars) -> bool:
    return h >= _f(svg, "height", 1e9) * 0.98


def _legend(svg, texts, marks) -> dict[str, str]:
    names = {}
    for r in svg.find_all(["rect", "circle", "line"]):
        fill = r.get("fill") or r.get("stroke") or ""
        size = max(_f(r, "width"), _f(r, "height"), 2 * _f(r, "r"))
        if fill in marks and fill not in names and 0 < size <= 24:
            dx, dy = _offset(r)
            x, y = _f(r, "x") + _f(r, "cx") + dx, _f(r, "y") + _f(r, "cy") + dy
            near = [(tx - x, s) for tx, ty, s in texts if 0 < tx - x < 60 and abs(ty - y) < 16]
            if near:
                names[fill] = min(near)[1]
    return {f: names.get(f, f) for f in marks}


# ---------------------------------------------------------------- charts that a script draws

class _Js:
    """Reads the literals in a script: {labels: ['Jan', "Feb"], data: [1, 2]}. Functions and calls are stepped over, names are looked up."""
    WORD = re.compile(r"[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*")
    NUMBER = re.compile(r"[-+]?(?:\d[\d_]*\.?\d*(?:[eE][-+]?\d+)?|\.\d+)")
    GAP = re.compile(r"(?:\s+|//[^\n]*|/\*.*?\*/)*", re.S)

    def __init__(self, code: str):
        self.code, self.names, self.depth = code, {}, 0

    def skip(self, i: int) -> int:
        return self.GAP.match(self.code, i).end()

    def value(self, i: int):
        """(the value that starts here, where it ends). Raises ValueError when it is not a literal."""
        code, i = self.code, self.skip(i)
        c = code[i: i + 1]
        if c in "\"'`" and c:
            j, out = i + 1, []
            while j < len(code) and code[j] != c:
                if code[j] == "\\" and j + 1 < len(code):
                    e = code[j + 1]
                    if e == "u" and re.match(r"[0-9a-fA-F]{4}", code[j + 2: j + 6]):
                        out.append(chr(int(code[j + 2: j + 6], 16)))
                        j += 6
                        continue
                    out.append({"n": "\n", "t": "\t"}.get(e, e))
                    j += 2
                    continue
                out.append(code[j])
                j += 1
            return "".join(out), j + 1
        if c in "[{" and c:
            self.depth += 1
            if self.depth > 40:
                raise ValueError("too deep")
            try:
                return self.items(i) if c == "[" else self.fields(i)
            finally:
                self.depth -= 1
        if m := self.NUMBER.match(code, i):
            x = float(m[0].replace("_", ""))
            return (int(x) if x == int(x) and "e" not in m[0].lower() and "." not in m[0] else x), m.end()
        if m := self.WORD.match(code, i):
            word, j = m[0], m.end()
            if word in ("true", "false", "null", "undefined", "NaN"):
                return {"true": True, "false": False}.get(word), j
            if word == "new":
                k = self.skip(j)
                if (d := re.compile(r"Date\(\s*([\"'])([^\"']+)\1\s*\)").match(code, k)):
                    return d[2], d.end()
                if (d := re.compile(r"Date\(\s*(\d{4})\s*,\s*(\d{1,2})(?:\s*,\s*(\d{1,2}))?[^)]*\)").match(code, k)):
                    return f"{d[1]}-{int(d[2]) + 1:02d}" + (f"-{int(d[3]):02d}" if d[3] else ""), d.end()
            if word in self.names and code[self.skip(j): self.skip(j) + 1] not in ("(", ".", "["):
                return self.names[word], j
        raise ValueError("not a literal")

    def past(self, i: int) -> int:
        """Steps over anything up to the next comma or closing bracket on this level."""
        deep, code = 0, self.code
        while i < len(code):
            c = code[i]
            if c in "\"'`":
                i += 1
                while i < len(code) and code[i] != c:
                    i += 2 if code[i] == "\\" else 1
            elif c in "([{":
                deep += 1
            elif c in ")]}":
                if not deep:
                    return i
                deep -= 1
            elif c == "," and not deep:
                return i
            i += 1
        raise ValueError("no end")

    def one(self, i: int):
        """A value with nothing but a comma or bracket after it, or None for an expression."""
        try:
            v, j = self.value(i)
            j = self.skip(j)
            if self.code[j: j + 1] in (",", "]", "}", ")"):
                return v, j
        except ValueError:
            pass
        return None, self.past(i)

    def items(self, i: int):
        out, i = [], self.skip(i + 1)
        while self.code[i: i + 1] != "]":
            if self.code[i: i + 3] == "...":
                v, i = self.one(i + 3)
                out += v if isinstance(v, list) else []
            else:
                v, i = self.one(i)
                out.append(v)
            i = self.skip(i)
            if self.code[i: i + 1] == ",":
                i = self.skip(i + 1)
            elif self.code[i: i + 1] != "]":
                raise ValueError("list")
        return out, i + 1

    def fields(self, i: int):
        out, i = {}, self.skip(i + 1)
        while self.code[i: i + 1] != "}":
            if self.code[i: i + 1] in "\"'`":
                key, i = self.value(i)
            elif m := re.compile(r"[\w$]+").match(self.code, i):
                key, i = m[0], m.end()
            else:
                key, i = "", self.past(i)
            i = self.skip(i)
            if self.code[i: i + 1] == ":":
                out[key], i = self.one(i + 1)
            elif self.code[i: i + 1] in (",", "}") and key in self.names:  # {labels, data}
                out[key] = self.names[key]
            else:
                i = self.past(i)
            i = self.skip(i)
            if self.code[i: i + 1] == ",":
                i = self.skip(i + 1)
            elif self.code[i: i + 1] != "}":
                raise ValueError("object")
        return out, i + 1


_GIVEN = re.compile(r"(?:\b(?:const|let|var)\s+|[,;\n{]\s*|\bwindow\.)([A-Za-z_$][\w$]*)\s*=(?!=)\s*(?=[\[{\"'\d-])")
_DRAWS = re.compile(r"\bnew\s+(?:Chart|ApexCharts|Highcharts\.Chart|Chartist\.\w+|frappe\.Chart|Morris\.\w+|google\.visualization\.\w+)\s*\(|\b(?:Highcharts\.(?:chart|stockChart)|Plotly\.(?:newPlot|plot|react)|vegaEmbed|c3\.generate|bb\.generate|Morris\.(?:Bar|Line|Donut|Area)|\w+\.setOption|"
                    r"(?:google\.visualization\.)?arrayToDataTable|\w+\.addRows|Recharts|\$\([^)]*\)\.highcharts)\s*\(")
CHART_BOX = re.compile(r"chart|graph|plot|viz|vis\b|diagram", re.I)


def read_scripts(soup) -> list[dict]:
    """The numbers behind charts that inline scripts draw, whichever library does the drawing."""
    found, boxes = [], bool(soup.find(["canvas", "svg"]) or soup.find(attrs={"id": CHART_BOX}) or soup.find(attrs={"class": CHART_BOX}))
    for s in soup.find_all("script"):
        code = s.string or ""
        kind = (s.get("type") or "").lower()
        if len(code) > 400_000 or "json" in kind and "ld+json" in kind or not (_DRAWS.search(code) or boxes and re.search(r"\bd3\.|labels|datasets|values|series|\bdata\b", code)):
            continue
        js = _Js(code)
        for m in _GIVEN.finditer(code):
            try:
                js.names[m[1]] = js.value(m.end())[0]
            except (ValueError, IndexError, RecursionError):
                continue
        before = len(found)
        if "json" in kind:
            try:
                found += _charts_in(json.loads(code))
            except ValueError:
                pass
            continue
        for m in _DRAWS.finditer(code):
            target, given, i = "", [], m.end()
            try:
                while js.code[(i := js.skip(i)): i + 1] not in (")", ""):
                    v, j = js.one(i)
                    if v is None and (at := re.search(r"[\"'#]+([\w-]+)[\"']", code[i:j])):
                        target = target or at[1]
                    elif isinstance(v, str):
                        target = target or v.lstrip("#")
                    given.append(v)
                    i = js.skip(j)
                    i += code[i: i + 1] == ","
            except (ValueError, IndexError, RecursionError):
                pass
            if not target and (at := re.search(r"getElementById\(\s*[\"']([\w-]+)", code[max(0, m.start() - 400): m.end()])):
                target = at[1]
            first = next((g for g in given if isinstance(g, (dict, list))), None)
            if isinstance(first, list) and "Plotly" in m[0]:
                layout = next((g for g in given[given.index(first) + 1:] if isinstance(g, dict)), {})
                first = {"plotly": first, "layout": layout}
            elif isinstance(first, list) and re.search(r"arrayToDataTable|addRows", m[0]):
                heads = re.findall(r"addColumn\(\s*[\"']\w+[\"']\s*,\s*[\"']([^\"']+)", code) if "addRows" in m[0] else []
                first = {"rows": ([heads] if heads else []) + first}
            for c in _charts_in(first) if first is not None else []:
                found.append(c | {"target": target})
        if len(found) == before and boxes:  # a drawing library with the numbers in a variable of their own
            for name, v in js.names.items():
                if isinstance(v, list) and len(v) >= 3 and all(isinstance(x, dict) for x in v) and (c := _records(v)):
                    found.append(c)
                elif isinstance(v, dict):
                    found += _charts_in(v)
    seen, out = set(), []
    for c in found:
        key = json.dumps([c["labels"], [x["data"] for x in c["series"]]], default=str)
        if key not in seen and c["series"] and any(_plain(x) for s in c["series"] for x in s["data"]):
            seen.add(key)
            out.append(c)
    return out[:12]


def _plain(v) -> bool:
    v = v.get("value", v.get("y")) if isinstance(v, dict) else v[-1] if isinstance(v, (list, tuple)) and v else v
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _text(v) -> str:
    return " ".join(map(_text, v)) if isinstance(v, list) else _text(v.get("text") or v.get("content") or "") if isinstance(v, dict) else str(v) if isinstance(v, (str, int, float)) and not isinstance(v, bool) else ""


def _records(rows: list) -> dict | None:
    """[{month: "Jan", rain: 88}, …]: the first field with words names the rows, the numbers are the columns."""
    keys = [k for k in rows[0] if sum(k in r for r in rows) >= 0.8 * len(rows)]
    numbers = [k for k in keys if all(_plain(r.get(k)) for r in rows if r.get(k) is not None) and not re.fullmatch(r"id|idx|index|order|sort|width|height|left|top|page|lat|lng|lon|zoom|size|radius", k, re.I)]
    name = next((k for k in keys if k not in numbers), None) or next((k for k in numbers if re.search(r"year|date|month|day|x$", k, re.I)), None)
    numbers = [k for k in numbers if k != name]
    if name is None or not numbers or len(numbers) > 12:
        return None
    return {"title": "", "labels": [_text(r.get(name)) for r in rows], "series": [{"name": k, "data": [r.get(k) for r in rows]} for k in numbers]}


def _charts_in(o) -> list[dict]:
    """The labels and series in one chart's settings."""
    if isinstance(o, list):
        return [c] if len(o) >= 3 and all(isinstance(x, dict) for x in o) and (c := _records(o)) else []
    if not isinstance(o, dict):
        return []
    title = _text(o.get("title")) or _text(((o.get("options") or {}).get("title") if isinstance(o.get("options"), dict) else "")) or _text((((o.get("options") or {}).get("plugins") or {}).get("title")) if isinstance(o.get("options"), dict) and isinstance(o["options"].get("plugins"), dict) else "")
    lists = lambda v: isinstance(v, list) and len(v) > 0
    if lists(o.get("rows")) and all(isinstance(r, list) for r in o["rows"]):  # Google
        head, body = o["rows"][0], o["rows"][1:]
        if not body or any(_plain(x) for x in head[1:]):
            head, body = ["", *[f"value {i}" for i in range(1, len(o["rows"][0]))]], o["rows"]
        wide = [i for i in range(1, len(head)) if any(_plain(r[i]) for r in body if i < len(r))]
        return [{"title": title, "labels": [_text(r[0]) for r in body if r], "series": [{"name": _text(head[i]) or "value", "data": [r[i] if i < len(r) else None for r in body if r]} for i in wide]}] if wide else []
    if lists(o.get("plotly")):
        out, name = [], _text((o.get("layout") or {}).get("title"))
        for tr in o["plotly"]:
            if not isinstance(tr, dict):
                continue
            x, y = (tr.get("labels"), tr.get("values")) if tr.get("type") == "pie" else (tr.get("y"), tr.get("x")) if tr.get("orientation") == "h" else (tr.get("x"), tr.get("y"))
            if lists(x) and lists(y):
                same = next((c for c in out if c["labels"] == [_text(v) for v in x]), None)
                line = {"name": _text(tr.get("name")) or "value", "data": y}
                same["series"].append(line) if same else out.append({"title": name, "labels": [_text(v) for v in x], "series": [line]})
        return out
    if isinstance(o.get("data"), dict) and lists(o["data"].get("values")) and all(isinstance(r, dict) for r in o["data"]["values"]):  # Vega
        c = _records(o["data"]["values"])
        return [c | {"title": title}] if c else []
    data = o.get("data") if isinstance(o.get("data"), dict) else o
    if lists(data.get("datasets")):  # Chart.js
        sets = [d for d in data["datasets"] if isinstance(d, dict) and lists(d.get("data"))]
        labels = data.get("labels") if lists(data.get("labels")) else [x.get("x") if isinstance(x, dict) else i + 1 for i, x in enumerate(sets[0]["data"])] if sets else []
        return [{"title": title, "labels": [_text(x) for x in labels], "series": [{"name": _text(d.get("label")) or "value", "data": d["data"]} for d in sets]}] if sets else []
    axis = lambda k: next((a for a in (o.get(k) if isinstance(o.get(k), list) else [o.get(k)]) if isinstance(a, dict)), {})
    labels = next((v for v in (axis("xAxis").get("categories"), axis("xAxis").get("data"), axis("yAxis").get("data"), axis("yAxis").get("categories"), axis("xaxis").get("categories"), data.get("labels"), o.get("labels")) if lists(v)), [])
    source = o.get("dataset", {}).get("source") if isinstance(o.get("dataset"), dict) else None  # ECharts with its numbers apart
    if lists(source):
        return _charts_in({"rows": source, "title": title}) if all(isinstance(r, list) for r in source) else _charts_in(source)
    if lists(o.get("series")):
        if all(_plain(v) and not isinstance(v, (dict, list)) for v in o["series"]):  # a pie: its parts are the series
            return [{"title": title, "labels": [_text(x) for x in labels], "series": [{"name": "value", "data": o["series"]}]}]
        lines = [s if isinstance(s, dict) else {"data": s} for s in o["series"] if isinstance(s, (dict, list))]
        lines = [s for s in lines if lists(s.get("data"))]
        if lines and not labels:
            first = lines[0]["data"]
            labels = [x.get("name", x.get("x", x.get("category"))) if isinstance(x, dict) else x[0] if isinstance(x, list) and len(x) > 1 else i + 1 for i, x in enumerate(first)]
            lines = [s | {"data": [x[1] if isinstance(x, list) and len(x) > 1 else x for x in s["data"]]} for s in lines]
        return [{"title": title, "labels": [_text(x) for x in labels], "series": [{"name": _text(s.get("name")) or "value", "data": s["data"]} for s in lines]}] if lines else []
    if lists(data.get("columns")) and all(isinstance(c, list) for c in data["columns"]):  # c3
        cols = {str(c[0]): c[1:] for c in data["columns"] if c}
        x = cols.pop(str(data.get("x")), None) or labels
        return [{"title": title, "labels": [_text(v) for v in x], "series": [{"name": k, "data": v} for k, v in cols.items()]}]
    if lists(data.get("data")) and all(isinstance(r, dict) for r in data["data"]):  # Morris, AmCharts
        c = _records(data["data"])
        return [c | {"title": title}] if c else []
    if lists(labels) and isinstance(data.get("data"), list) and all(_plain(v) for v in data["data"]):
        return [{"title": title, "labels": [_text(x) for x in labels], "series": [{"name": _text(data.get("label")) or "value", "data": data["data"]}]}]
    return []
