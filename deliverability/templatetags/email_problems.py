"""{% email_problem address %}: a warning when Postmark reported a bounce or spam complaint for it."""

from django import template

from deliverability.lookup import latest_problem

register = template.Library()


@register.inclusion_tag("deliverability/_email_problem.html")
def email_problem(email: str) -> dict:
    return {"problem": latest_problem(email)}
