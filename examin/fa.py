"""Text helpers. The app is English-only, so text is shown as-is.

`fa()` is kept as the single place where every displayed string passes
(kept as one hook for text display)."""


def fa(text):
    return "" if text is None else str(text)


def wrap_lines(text, font, max_width):
    """Breaks text into lines by measured width (word by word)."""
    lines = []
    for para in str(text or "").split("\n"):
        cur = ""
        for w in para.split(" "):
            cand = w if not cur else cur + " " + w
            if cur and font.measure(cand) > max_width:
                lines.append(cur)
                cur = w
            else:
                cur = cand
        lines.append(cur)
    return lines


def shorten(text, n=60):
    s = str(text or "").replace("\n", " ")
    return s if len(s) <= n else s[: n - 1] + "…"
