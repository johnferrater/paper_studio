"""Template helpers shared across every app."""

from django import template

register = template.Library()


@register.filter
def display_name(user, default=""):
    """Return a person's full name, falling back to their username.

    Accepts an optional default so nullable relations (for example a project
    without an adviser) render a readable placeholder instead of raising.
    """
    if user is None:
        return default
    full_name = user.get_full_name().strip()
    if full_name:
        return full_name
    username = user.get_username()
    return username or default
