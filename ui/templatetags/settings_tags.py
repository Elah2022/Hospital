"""Template tags for formatting based on hospital settings."""

from django import template
from ui.utils import format_currency, format_date, format_datetime, get_settings_formats

register = template.Library()


@register.filter
def currency(value):
    """Format a value as currency using hospital settings."""
    settings = get_settings_formats()
    return format_currency(value, settings['currency'])


@register.filter
def hospital_date(value):
    """Format a date using hospital settings."""
    settings = get_settings_formats()
    return format_date(value, settings['date_format'])


@register.filter
def hospital_datetime(value):
    """Format a datetime using hospital settings."""
    settings = get_settings_formats()
    return format_datetime(value, settings['date_format'])


@register.simple_tag
def currency_symbol():
    """Return the current currency symbol."""
    from ui.utils import get_currency_symbol
    settings = get_settings_formats()
    return get_currency_symbol(settings['currency'])


@register.filter
def split_comma(value):
    """Split a string by comma and return a list of non-empty items."""
    if not value:
        return []
    return [item.strip() for item in value.split(',') if item.strip()]
