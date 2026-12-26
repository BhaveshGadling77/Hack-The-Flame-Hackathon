"""Read numbers out of SVG charts and chart scripts, so a chart is more than a blank space."""
import json
import re

NUM = re.compile(r"^[\s$€£₹~<>+]*(-?\d[\d,]*(?:\.\d+)?)\s*([%kKmMbB]?)[^\d]{0,12}$")
SCALE = {"k": 1e3, "m": 1e6, "b": 1e9}


def number(text: str) -> float | None:
    m = NUM.match(text.replace("−", "-"))
    return float(m[1].replace(",", "")) * SCALE.get(m[2].lower(), 1) if m else None


def fmt(v) -> str:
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


def read_scripts(soup) -> list[dict]:
    """Chart.js-style configs written inline: labels: [...], data: [...]."""
    found = []
    for s in soup.find_all("script"):
        code = s.string or ""
        if "labels" not in code or "data" not in code:
            continue
        for m in re.finditer(r"[\"']?labels[\"']?\s*:\s*(\[[^\[\]]*\])", code):
            tail = code[m.end(): m.end() + 6000].split("labels", 1)[0]
            try:
                labels = _loads(m[1])
                series = []
                for d in re.finditer(r"[\"']?data[\"']?\s*:\s*(\[[^\[\]]*\])", tail):
                    around = tail[max(0, d.start() - 200): d.end() + 200]
                    name = re.search(r"[\"']?label[\"']?\s*:\s*([\"'])(.*?)\1", around)
                    series.append({"name": name[2] if name else "value", "data": _loads(d[1])})
            except ValueError:
                continue
            if series:
                found.append({"title": "", "labels": labels, "series": series})
    return found


def _loads(js: str) -> list:
    return json.loads(re.sub(r",\s*\]", "]", re.sub(r"'([^']*)'", lambda m: json.dumps(m[1]), js)))
