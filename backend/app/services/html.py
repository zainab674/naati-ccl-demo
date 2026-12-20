"""HTML sanitising for admin-authored course text (lessons, notes, Course at a Glance), via nh3.

Staff paste HTML written elsewhere, so the allow-list is broad: headings, layout blocks, tables, figures, inline styles
(a safe subset of CSS properties), classes, and video embeds from known hosts. Scripts, event handlers, forms and
positioning that could cover the page stay out, including the site's own positioning classes."""
import re

import nh3

TAGS = {
    # text
    "p", "br", "strong", "b", "em", "i", "u", "s", "del", "ins", "mark", "small", "sup", "sub", "abbr", "cite", "q",
    "code", "pre", "kbd", "span", "div", "blockquote", "hr",
    "h1", "h2", "h3", "h4", "h5", "h6",
    # lists
    "ul", "ol", "li", "dl", "dt", "dd",
    # layout
    "section", "article", "header", "footer", "aside", "figure", "figcaption", "details", "summary",
    # links and media
    "a", "img", "iframe", "video", "audio", "source",
    # tables
    "table", "caption", "colgroup", "col", "thead", "tbody", "tfoot", "tr", "th", "td",
}
# Inline SVG for icons and illustrations: shapes, text, gradients, clip paths and masks. Left out on purpose: <script>,
# <style>, <foreignObject> (could hold any HTML), <a>, <image>, <animate>/<set> (can rewrite an href to javascript:),
# and <textPath>. Tag names are case-sensitive here (linearGradient, not lineargradient).
SVG_TAGS = {
    "svg", "g", "defs", "symbol", "use", "title", "desc",
    "path", "circle", "ellipse", "rect", "line", "polyline", "polygon", "text", "tspan",
    "linearGradient", "radialGradient", "stop", "clipPath", "mask", "pattern", "marker",
}
SVG_ATTRIBUTES = {
    "id", "viewBox", "xmlns", "xmlns:xlink", "version", "width", "height", "preserveAspectRatio",
    "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry", "fx", "fy", "dx", "dy", "d", "points",
    "pathLength", "transform", "opacity", "visibility", "display",
    "fill", "fill-opacity", "fill-rule", "clip-rule", "clip-path", "mask", "color",
    "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin", "stroke-miterlimit", "stroke-dasharray",
    "stroke-dashoffset", "stroke-opacity", "vector-effect", "shape-rendering",
    "offset", "stop-color", "stop-opacity", "gradientUnits", "gradientTransform", "spreadMethod",
    "clipPathUnits", "maskUnits", "maskContentUnits", "patternUnits", "patternContentUnits", "patternTransform",
    "marker-start", "marker-mid", "marker-end", "markerWidth", "markerHeight", "markerUnits", "refX", "refY", "orient",
    "font-family", "font-size", "font-weight", "font-style", "text-anchor", "dominant-baseline", "letter-spacing",
    "href", "xlink:href", "role", "aria-hidden", "aria-label", "focusable",
}
GENERIC = {"style", "class", "title", "dir", "lang", "align"}
ATTRIBUTES = {
    "*": GENERIC,
    "a": {"href", "target"},
    "img": {"src", "alt", "width", "height", "loading"},
    "iframe": {"src", "width", "height", "allow", "allowfullscreen", "frameborder", "loading"},
    "video": {"src", "controls", "poster", "width", "height", "preload", "muted", "loop", "playsinline"},
    "audio": {"src", "controls", "preload", "loop"},
    "source": {"src", "type"},
    "td": {"colspan", "rowspan", "width", "valign"}, "th": {"colspan", "rowspan", "width", "valign", "scope"},
    "col": {"span", "width"}, "colgroup": {"span"},
    "ol": {"start", "type", "reversed"}, "li": {"value"},
    "details": {"open"},
    "table": {"width", "border", "cellpadding", "cellspacing"},
    **{tag: SVG_ATTRIBUTES for tag in SVG_TAGS},
}
# Inline CSS kept on any element. No position, z-index or similar: pasted HTML must not be able to cover the page.
STYLE_PROPERTIES = {
    "color", "background", "background-color", "font", "font-family", "font-size", "font-style", "font-weight",
    "line-height", "letter-spacing", "text-align", "text-decoration", "text-transform", "text-indent",
    "white-space", "word-break", "vertical-align", "list-style", "list-style-type",
    "margin", "margin-top", "margin-right", "margin-bottom", "margin-left",
    "padding", "padding-top", "padding-right", "padding-bottom", "padding-left",
    "border", "border-top", "border-right", "border-bottom", "border-left", "border-color", "border-style",
    "border-width", "border-radius", "border-collapse", "border-spacing",
    "width", "max-width", "min-width", "height", "max-height", "min-height", "aspect-ratio",
    "display", "float", "clear", "gap", "row-gap", "column-gap", "flex", "flex-direction", "flex-wrap",
    "justify-content", "align-items", "align-self", "align-content", "justify-items", "justify-self",
    "place-items", "place-content", "place-self", "flex-grow", "flex-shrink", "flex-basis", "order",
    "grid", "grid-template", "grid-template-columns", "grid-template-rows", "grid-template-areas",
    "grid-auto-columns", "grid-auto-rows", "grid-auto-flow", "grid-area",
    "grid-column", "grid-column-start", "grid-column-end", "grid-row", "grid-row-start", "grid-row-end",
    "grid-gap", "grid-row-gap", "grid-column-gap",
    "object-fit", "object-position", "overflow", "overflow-x", "overflow-y", "box-shadow", "opacity", "box-sizing",
    "background-image", "background-size", "background-position", "background-repeat",
    # SVG presentation properties, for icons styled inline
    "fill", "fill-opacity", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin", "stroke-dasharray",
    "stroke-opacity", "stop-color", "stop-opacity",
}
# A style value is dropped if it holds any of these: old IE script hooks, escapes and comments that could hide a
# property name, or markup.
UNSAFE_STYLE_VALUE = re.compile(r"expression\s*\(|javascript:|vbscript:|behaviou?r\s*:|-moz-binding|@import|"
                                r"\\|/\*|<|>", re.I)
# url(...) is kept only for https images and same-document references such as an SVG gradient (url(#g1)).
STYLE_URL = re.compile(r"url\(\s*(['\"]?)(.*?)\1\s*\)", re.I | re.S)
SAFE_URL = re.compile(r"^(https://|#[\w.-]+$)", re.I)
# Embedded players allowed in an <iframe>. Anything else is dropped (an iframe could show any site inside the lesson).
EMBED_HOSTS = re.compile(r"^https://(www\.)?(youtube\.com|youtube-nocookie\.com|player\.vimeo\.com|"
                         r"drive\.google\.com|docs\.google\.com|loom\.com|www\.loom\.com)/", re.I)


# Tailwind classes the site's own CSS defines that would let pasted HTML cover or escape the page (e.g. "fixed inset-0
# z-50"). Matched after any variant prefix such as "lg:" or "!".
UNSAFE_CLASS = re.compile(r"^-?(fixed|absolute|sticky|relative|static|inset|top|right|bottom|left|start|end|z|"
                          r"translate|-?translate|scale|rotate|transform|pointer-events|h-screen|w-screen|"
                          r"min-h-screen|max-h-screen|h-dvh|min-h-dvh|w-dvw|isolate|contents|hidden|invisible|"
                          r"sr-only|not-sr-only|overflow|backdrop|outline)(-|$)")
# Permissions an embedded player gets: the same for every embed, whatever the pasted HTML asked for.
IFRAME_ALLOW = "autoplay; encrypted-media; fullscreen; picture-in-picture"


def _safe_classes(value: str) -> str | None:
    keep = [c for c in value.split() if not UNSAFE_CLASS.match(c.rsplit(":", 1)[-1].lstrip("!"))]
    return " ".join(keep) or None


def _split_declarations(style: str) -> list[str]:
    """Split on ';' outside brackets and quotes, so repeat(3, minmax(0, 1fr)) or url("a;b") stays whole."""
    parts, depth, quote, start = [], 0, "", 0
    for i, ch in enumerate(style):
        if quote:
            quote = "" if ch == quote else quote
        elif ch in "'\"":
            quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(depth - 1, 0)
        elif ch == ";" and depth == 0:
            parts.append(style[start:i])
            start = i + 1
    parts.append(style[start:])
    return parts


def _safe_urls(value: str) -> bool:
    return all(SAFE_URL.match(m.group(2).strip()) for m in STYLE_URL.finditer(value))


def _safe_style(style: str) -> str | None:
    # Our own filter rather than nh3's: nh3 cuts nested functions (repeat(3, minmax(0, 1fr)) came out as
    # "repeat(3, minmax()"), which made browsers drop the whole grid rule.
    keep = []
    for decl in _split_declarations(style):
        name, sep, value = decl.partition(":")
        name, value = name.strip().lower(), value.strip()
        if not sep or not value or name not in STYLE_PROPERTIES:
            continue
        if UNSAFE_STYLE_VALUE.search(value) or "url(" in value.lower() and not _safe_urls(value):
            continue
        if value.count("(") != value.count(")"):
            continue
        keep.append(f"{name}:{value}")
    return ";".join(keep) or None


def _filter(tag: str, attr: str, value: str) -> str | None:
    if tag == "iframe" and attr == "src" and not EMBED_HOSTS.match(value):
        return None
    if tag == "iframe" and attr == "allow":
        return IFRAME_ALLOW
    if attr == "class":
        return _safe_classes(value)
    if attr == "style":
        return _safe_style(value)
    if tag in SVG_TAGS:
        # <use> may only point at a shape in the same SVG, and paint/clip references only at an id.
        if attr in ("href", "xlink:href"):
            return value if SAFE_URL.match(value.strip()) and value.strip().startswith("#") else None
        if "url(" in value.lower() and not all(m.group(2).strip().startswith("#") for m in STYLE_URL.finditer(value)):
            return None
        if re.search(r"javascript:|<", value, re.I):
            return None
    return value


def sanitize(html: str) -> str:
    cleaned = nh3.clean(html or "", tags=TAGS | SVG_TAGS, attributes=ATTRIBUTES, attribute_filter=_filter,
                        url_schemes={"http", "https", "mailto", "tel"}, link_rel="noopener noreferrer nofollow")
    # An iframe whose src was dropped would show an empty box (with or without text inside).
    return re.sub(r"<iframe(?![^>]*\ssrc=)[^>]*>.*?</iframe>", "", cleaned, flags=re.S | re.I)
