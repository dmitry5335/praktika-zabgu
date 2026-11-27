from django import template

register = template.Library()

BADGE = {
    "ok": {"approved", "active", "admitted", "completed", "accepted"},
    "warn": {"new", "signing", "review", "report_review"},
    "info": {"assigned", "in_order", "in_progress"},
    "bad": {"rejected", "rework"},
}


@register.filter
def badge(code):
    for cls, codes in BADGE.items():
        if code in codes:
            return cls
    return ""


@register.filter
def grade_label(value):
    return {5: "отлично", 4: "хорошо", 3: "удовлетворительно", 2: "неудовлетворительно"}.get(value, "")


@register.simple_tag(takes_context=True)
def active(context, *names):
    match = getattr(context["request"], "resolver_match", None)
    return "active" if match and match.url_name in names else ""
