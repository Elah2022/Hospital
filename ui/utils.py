"""Utility functions for formatting based on hospital settings."""

from datetime import datetime, date
from decimal import Decimal


def get_currency_symbol(currency_code):
    """Get the symbol for a currency code."""
    symbols = {
        'USD': '$',
        'EUR': '€',
        'COP': 'COP',
    }
    return symbols.get(currency_code, currency_code)


def format_currency(amount, currency_code='USD'):
    """Format an amount with the appropriate currency symbol."""
    if amount is None:
        return ''

    symbol = get_currency_symbol(currency_code)

    if currency_code == 'COP':
        # Colombian Pesos: COP 1.000.000
        formatted = f"{amount:,.0f}".replace(',', '.')
        return f"COP {formatted}"
    elif currency_code == 'EUR':
        # Euro: €1,000.00
        return f"€{amount:,.2f}"
    else:
        # USD: $1,000.00
        return f"${amount:,.2f}"


def format_date(date_value, date_format='MM/DD/YYYY'):
    """Format a date according to the specified format."""
    if date_value is None:
        return ''

    if isinstance(date_value, str):
        try:
            date_value = datetime.fromisoformat(date_value)
        except ValueError:
            return date_value

    format_map = {
        'MM/DD/YYYY': '%m/%d/%Y',
        'DD/MM/YYYY': '%d/%m/%Y',
        'YYYY-MM-DD': '%Y-%m-%d',
        'DD-MM-YYYY': '%d-%m-%Y',
    }

    python_format = format_map.get(date_format, '%m/%d/%Y')
    return date_value.strftime(python_format)


def format_datetime(datetime_value, date_format='MM/DD/YYYY', include_time=True):
    """Format a datetime according to the specified format."""
    if datetime_value is None:
        return ''

    if isinstance(datetime_value, str):
        try:
            datetime_value = datetime.fromisoformat(datetime_value)
        except ValueError:
            return datetime_value

    date_str = format_date(datetime_value, date_format)

    if include_time:
        time_str = datetime_value.strftime('%H:%M')
        return f"{date_str} {time_str}"

    return date_str


def get_settings_formats():
    """Get current format settings from GeneralSettings."""
    try:
        from ui.models import GeneralSettings
        settings = GeneralSettings.load()
        return {
            'currency': settings.currency,
            'date_format': settings.date_format,
            'time_zone': settings.time_zone,
        }
    except Exception:
        return {
            'currency': 'USD',
            'date_format': 'MM/DD/YYYY',
            'time_zone': 'America/New_York',
        }
