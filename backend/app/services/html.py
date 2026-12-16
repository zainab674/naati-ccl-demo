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
    "justify-content", "align-items", "align-self", "grid-template-columns", "grid-column",
    "object-fit", "overflow", "box-shadow", "opacity",
}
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


def _filter(tag: str, attr: str, value: str) -> str | None:
    if tag == "iframe" and attr == "src" and not EMBED_HOSTS.match(value):
        return None
    if tag == "iframe" and attr == "allow":
        return IFRAME_ALLOW
    if attr == "class":
        return _safe_classes(value)
    return value


def sanitize(html: str) -> str:
    cleaned = nh3.clean(html or "", tags=TAGS, attributes=ATTRIBUTES, attribute_filter=_filter,
                        filter_style_properties=STYLE_PROPERTIES, url_schemes={"http", "https", "mailto", "tel"},
                        link_rel="noopener noreferrer nofollow")
    # An iframe whose src was dropped would show an empty box (with or without text inside).
    return re.sub(r"<iframe(?![^>]*\ssrc=)[^>]*>.*?</iframe>", "", cleaned, flags=re.S | re.I)
