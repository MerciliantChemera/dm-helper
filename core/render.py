"""Console rendering primitives.

table(headers, rows, aligns, truncate_width) — ASCII table with column alignment.
kv_block(pairs) — vertical 'key: value' block.
section(title, body) — section with a title and underline.
hp_bar(current, max, width) — HP bar.

truncate_width (optional): if set, each cell is shortened to this width with '…'.
Useful for large lists to keep columns manageable.
"""


def _shorten(s: str, width: int) -> str:
    if width is None or len(s) <= width:
        return s
    if width <= 1:
        return "…"
    return s[: width - 1] + "…"


def table(headers, rows, aligns=None, truncate_width=None) -> str:
    rows = [[str(c) for c in r] for r in rows]
    if truncate_width:
        rows = [[_shorten(c, truncate_width) for c in r] for r in rows]
    headers = [str(h) for h in headers]
    n = len(headers)
    aligns = aligns or ["left"] * n

    widths = [len(h) for h in headers]
    for r in rows:
        for i in range(min(n, len(r))):
            widths[i] = max(widths[i], len(r[i]))

    def fmt(cells, al):
        out = []
        for i in range(n):
            cell = cells[i] if i < len(cells) else ""
            if aligns[i] == "right":
                out.append(cell.rjust(widths[i]))
            elif aligns[i] == "center":
                out.append(cell.center(widths[i]))
            else:
                out.append(cell.ljust(widths[i]))
        return " | ".join(out)

    sep = "-+-".join("-" * w for w in widths)
    lines = [fmt(headers, ["center"] * n), sep]
    for r in rows:
        lines.append(fmt(r, aligns))
    return "\n".join(lines)


def kv_block(pairs, key_width=None) -> str:
    if not pairs:
        return ""
    kw = key_width or max(len(str(k)) for k, _ in pairs)
    return "\n".join(f"{str(k).ljust(kw)}  {v}" for k, v in pairs)


def section(title: str, body: str) -> str:
    bar = "─" * max(8, len(title) + 2)
    return f"\n{title}\n{bar}\n{body}\n"


def hp_bar(current: int, maximum: int, width: int = 12) -> str:
    if maximum <= 0:
        return "[" + "?" * width + "]"
    filled = max(0, min(width, int(width * current / maximum)))
    return "[" + "#" * filled + "." * (width - filled) + "]"
