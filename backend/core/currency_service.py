import datetime
import numpy as np

SUPPORTED_CURRENCIES = {'USD', 'INR', 'EUR', 'GBP'}
DEFAULT_REPORTING_CURRENCY = 'INR'


def validate_currency_config(config, default_dataset_currency=None):
    """
    Validate manager-confirmed dataset currency, reporting currency (default INR),
    explicit exchange rate, and effective date without inventing rates.
    """
    if not isinstance(config, dict):
        raise ValueError("currency_config must be a JSON object.")

    raw_ds_cur = config.get('dataset_currency', default_dataset_currency)
    if raw_ds_cur is not None and str(raw_ds_cur).strip() != '':
        dataset_currency = str(raw_ds_cur).strip().upper()
        if dataset_currency not in SUPPORTED_CURRENCIES:
            raise ValueError(f"Unsupported dataset_currency '{dataset_currency}'. Supported: {sorted(SUPPORTED_CURRENCIES)}")
    else:
        dataset_currency = None

    raw_rep_cur = config.get('reporting_currency', DEFAULT_REPORTING_CURRENCY)
    reporting_currency = str(raw_rep_cur or DEFAULT_REPORTING_CURRENCY).strip().upper()
    if reporting_currency not in SUPPORTED_CURRENCIES:
        raise ValueError(f"Unsupported reporting_currency '{reporting_currency}'. Supported: {sorted(SUPPORTED_CURRENCIES)}")

    if dataset_currency is None:
        raise ValueError("dataset_currency must be specified before configuring currency conversion.")

    confirmed = config.get('confirmed_by_manager') is True
    if not confirmed:
        raise ValueError("Currency conversion requires explicit manager confirmation ('confirmed_by_manager': true).")

    if dataset_currency == reporting_currency:
        rate = 1.0
    else:
        if config.get('exchange_rate') is None or str(config.get('exchange_rate')).strip() == '':
            raise ValueError(f"An explicit exchange_rate is required to convert {dataset_currency} to {reporting_currency}.")
        try:
            rate = float(config['exchange_rate'])
        except (TypeError, ValueError):
            raise ValueError("exchange_rate must be a valid positive number.")
        if not np.isfinite(rate) or rate <= 0:
            raise ValueError("exchange_rate must be a finite number greater than 0.")

    eff_date = config.get('effective_date')
    if eff_date is not None and str(eff_date).strip() != '':
        eff_date = str(eff_date).strip()
    else:
        eff_date = datetime.date.today().isoformat()

    return {
        'dataset_currency': dataset_currency,
        'reporting_currency': reporting_currency,
        'exchange_rate': round(rate, 6),
        'conversion_direction': f"{dataset_currency}->{reporting_currency}",
        'effective_date': eff_date,
        'confirmed_by_manager': True,
    }


def resolve_currency_context(dataset_currency=None, currency_config=None, reporting_currency=DEFAULT_REPORTING_CURRENCY):
    """
    Resolve the active currency conversion context without mutating source values
    or inventing exchange rates.
    """
    rep_cur = str(reporting_currency or DEFAULT_REPORTING_CURRENCY).strip().upper()
    ds_cur = dataset_currency

    if isinstance(currency_config, dict):
        if currency_config.get('dataset_currency'):
            ds_cur = str(currency_config['dataset_currency']).strip().upper()
        if currency_config.get('reporting_currency'):
            rep_cur = str(currency_config['reporting_currency']).strip().upper()

    if ds_cur is None:
        return {
            'dataset_currency': None,
            'reporting_currency': rep_cur,
            'display_currency': None,
            'conversion_applied': False,
            'conversion_factor': 1.0,
            'exchange_rate': None,
            'conversion_direction': None,
            'effective_date': None,
            'conversion_status': 'unknown_dataset_currency',
            'conversion_unavailable_reason': (
                f"Source dataset currency is unknown; {rep_cur} conversion requires manager confirmation of dataset currency and exchange rate."
            ),
        }

    if ds_cur == rep_cur:
        return {
            'dataset_currency': ds_cur,
            'reporting_currency': rep_cur,
            'display_currency': rep_cur,
            'conversion_applied': True,
            'conversion_factor': 1.0,
            'exchange_rate': 1.0,
            'conversion_direction': f"{ds_cur}->{rep_cur}",
            'effective_date': (currency_config or {}).get('effective_date'),
            'conversion_status': 'same_currency',
            'conversion_unavailable_reason': None,
        }

    # Cross-currency conversion requires confirmed exchange_rate
    if (
        isinstance(currency_config, dict)
        and currency_config.get('confirmed_by_manager') is True
        and currency_config.get('exchange_rate') is not None
    ):
        rate = float(currency_config['exchange_rate'])
        if np.isfinite(rate) and rate > 0:
            return {
                'dataset_currency': ds_cur,
                'reporting_currency': rep_cur,
                'display_currency': rep_cur,
                'conversion_applied': True,
                'conversion_factor': rate,
                'exchange_rate': rate,
                'conversion_direction': f"{ds_cur}->{rep_cur}",
                'effective_date': currency_config.get('effective_date'),
                'conversion_status': 'converted',
                'conversion_unavailable_reason': None,
            }

    return {
        'dataset_currency': ds_cur,
        'reporting_currency': rep_cur,
        'display_currency': ds_cur,
        'conversion_applied': False,
        'conversion_factor': 1.0,
        'exchange_rate': None,
        'conversion_direction': None,
        'effective_date': None,
        'conversion_status': 'missing_exchange_rate',
        'conversion_unavailable_reason': (
            f"{rep_cur} conversion is unavailable because no manager-confirmed {ds_cur}->{rep_cur} exchange rate is configured. Displaying original {ds_cur} values."
        ),
    }


def convert_amount(amount, currency_context):
    """Convert a single monetary amount once using currency_context['conversion_factor']."""
    if amount is None:
        return None
    factor = float((currency_context or {}).get('conversion_factor', 1.0))
    return round(float(amount) * factor, 2)
