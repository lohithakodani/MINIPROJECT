"""Intelligent churn target detection and predictive feature selection."""

import pandas as pd

from core.churn_labeler import COMMON_POST_CHURN_LEAKAGE_COLUMNS

# Columns that must NEVER be auto-selected as churn target
NON_TARGET_COLUMNS = {
    'customer_id',
    'customer id',
    'customerid',
    'user_id',
    'user id',
    'account_id',
    'account id',
    'payment method',
    'payment_method',
    'country',
    'state',
    'city',
    'zip code',
    'postal code',
    'gender',
    'senior citizen',
    'partner',
    'dependents',
    'contract',
    'paperless billing',
    'internet service',
    'phone service',
    'multiple lines',
    'online security',
    'online backup',
    'device protection',
    'tech support',
    'streaming tv',
    'streaming movies',
    'plan_type',
    'plan',
    'subscription_plan',
    'device_type',
    'region',
}

INDUSTRY_TARGET_PREFERENCES = {
    'telco': ['churn label', 'churn value', 'churn', 'churned', 'is_churned'],
    'ride_hailing': ['churned', 'is_churned', 'churn', 'churn_flag', 'churn_label', 'churn_value'],
    'ecommerce': ['churned', 'is_churned', 'churn', 'churn_flag', 'churn_label', 'churn_value'],
    'subscription': ['churned', 'is_churned', 'churn', 'churn_flag', 'churn_status', 'churn_label', 'churn_value'],
}

GENERIC_TARGET_NAMES = {
    'churn',
    'churned',
    'is_churn',
    'is_churned',
    'churn label',
    'churn_label',
    'churn value',
    'churn_value',
    'churn flag',
    'churn_flag',
    'churn_status',
    'churn status',
    'target',
    'label',
}

IDENTIFIER_HINTS = {
    'customer_id',
    'customer id',
    'customerid',
    'user_id',
    'user id',
    'account_id',
    'account id',
    'subscriber_id',
    'rider_id',
    'shopper_id',
    'member_id',
}


def _infer_binary_mapping(series):
    """
    Inspect non-null unique values of a candidate target column.
    Returns (is_valid_binary, positive_values, negative_values, reason_if_invalid).
    """
    missing_count = int(series.isna().sum())
    non_null = series.dropna()
    raw_unique = []
    seen_repr = set()
    for val in non_null.tolist():
        key = (type(val).__name__, str(val))
        if key not in seen_repr:
            seen_repr.add(key)
            raw_unique.append(val)

    if len(raw_unique) != 2:
        return False, [], [], f"Expected 2 distinct values, found {len(raw_unique)}."

    if missing_count > 0:
        return False, [], [], f"Contains {missing_count} missing value(s)."

    norm_map = {}
    for v in raw_unique:
        if isinstance(v, bool):
            norm_map['true' if v else 'false'] = v
        elif isinstance(v, (int, float)) and v in (0, 1, 0.0, 1.0):
            norm_map['1' if int(v) == 1 else '0'] = int(v) if isinstance(v, int) or float(v).is_integer() else v
        else:
            norm_map[str(v).strip().lower()] = v

    keys = set(norm_map.keys())
    pair_rules = [
        ({'1', '0'}, '1', '0'),
        ({'yes', 'no'}, 'yes', 'no'),
        ({'true', 'false'}, 'true', 'false'),
        ({'churned', 'retained'}, 'churned', 'retained'),
        ({'churn', 'no churn'}, 'churn', 'no churn'),
        ({'y', 'n'}, 'y', 'n'),
    ]
    for expected_keys, pos_k, neg_k in pair_rules:
        if keys == expected_keys:
            return True, [norm_map[pos_k]], [norm_map[neg_k]], None

    return False, [], [], f"Ambiguous binary values: {[str(v) for v in raw_unique]}"


def detect_churn_target(df, industry_profile=None):
    """
    Automatically detect likely churn target columns using industry-specific
    preferences and column-value validation.
    Never auto-selects non-target columns (e.g. Payment Method, Country, Gender).
    """
    industry_id = getattr(industry_profile, 'industry_id', '') or ''
    preferred_order = INDUSTRY_TARGET_PREFERENCES.get(
        industry_id,
        ['churned', 'is_churned', 'churn', 'churn_label', 'churn_value', 'target'],
    )
    leakage_names = set(COMMON_POST_CHURN_LEAKAGE_COLUMNS) - {'churn label'}
    if industry_profile is not None:
        for col in industry_profile.get_leakage_columns():
            col_l = str(col).strip().lower()
            if col_l not in ('churn label', 'churn value'):
                leakage_names.add(col_l)

    candidates = []
    for col in df.columns:
        col_str = str(col)
        col_norm = col_str.strip().lower()

        if col_norm in NON_TARGET_COLUMNS or col_norm in leakage_names:
            continue

        is_preferred = col_norm in preferred_order
        is_generic = col_norm in GENERIC_TARGET_NAMES or ('churn' in col_norm and 'reason' not in col_norm and 'score' not in col_norm and 'date' not in col_norm)
        if not is_preferred and not is_generic:
            continue

        valid_binary, pos_vals, neg_vals, invalid_reason = _infer_binary_mapping(df[col])
        if not valid_binary:
            continue

        priority = preferred_order.index(col_norm) if is_preferred else 100
        candidates.append({
            'column': col_str,
            'positive_values': pos_vals,
            'negative_values': neg_vals,
            'priority': priority,
            'sample_values': [str(pos_vals[0]), str(neg_vals[0])],
        })

    candidates.sort(key=lambda c: c['priority'])

    if len(candidates) == 1:
        top = candidates[0]
        return {
            'status': 'detected',
            'recommended_target': top['column'],
            'positive_values': top['positive_values'],
            'negative_values': top['negative_values'],
            'candidates': candidates,
            'message': f"Detected '{top['column']}' as the churn target ({top['sample_values'][0]} = Churn, {top['sample_values'][1]} = Retained).",
        }

    if len(candidates) > 1:
        return {
            'status': 'ambiguous',
            'recommended_target': candidates[0]['column'],
            'positive_values': candidates[0]['positive_values'],
            'negative_values': candidates[0]['negative_values'],
            'candidates': candidates,
            'message': (
                f"Multiple possible churn target columns detected ({', '.join(c['column'] for c in candidates)}). "
                "Please confirm which target column to use."
            ),
        }

    return {
        'status': 'none',
        'recommended_target': None,
        'positive_values': [],
        'negative_values': [],
        'candidates': [],
        'message': (
            "No reliable churn target column was automatically detected. "
            "Please select a target column manually or configure an industry business rule."
        ),
    }


def analyze_feature_candidates(
    mapped_df,
    target_column=None,
    industry_profile=None,
    extra_leakage_cols=None,
    saved_selected_features=None,
):
    """
    Classify mapped_df columns into:
    - available_features (with industry-recommended highlights & dtype)
    - excluded_columns (with explicit exclusion reason: ID, target, leakage, constant/empty, duplicate)
    - selected_features (current active selection)
    """
    schema = industry_profile.get_schema() if industry_profile is not None else {}
    required_set = set(schema.get('required_fields', []))
    recommended_set = (
        set(schema.get('numeric_fields', []))
        | set((schema.get('categorical_fields') or {}).keys())
        | required_set
    )

    leakage_names = set(COMMON_POST_CHURN_LEAKAGE_COLUMNS)
    if industry_profile is not None:
        for col in industry_profile.get_leakage_columns():
            leakage_names.add(str(col).strip().lower())
    if extra_leakage_cols:
        for col in extra_leakage_cols:
            leakage_names.add(str(col).strip().lower())

    target_norm = str(target_column).strip().lower() if target_column else None

    available_features = []
    excluded_columns = []
    seen_norm = set()
    row_count = len(mapped_df)

    for col in mapped_df.columns:
        col_str = str(col)
        col_norm = col_str.strip().lower()
        series = mapped_df[col]

        if col_norm in seen_norm:
            excluded_columns.append({
                'name': col_str,
                'category': 'duplicate',
                'reason': 'Duplicate column name.',
            })
            continue
        seen_norm.add(col_norm)

        if target_norm and col_norm == target_norm:
            excluded_columns.append({
                'name': col_str,
                'category': 'target',
                'reason': 'Configured churn target column (excluded to prevent target leakage).',
            })
            continue

        if col_norm in IDENTIFIER_HINTS or (
            col_norm.endswith('_id') or col_norm.endswith(' id')
        ):
            excluded_columns.append({
                'name': col_str,
                'category': 'identifier',
                'reason': 'Customer/account identifier with no predictive value.',
            })
            continue

        if col_norm in leakage_names:
            excluded_columns.append({
                'name': col_str,
                'category': 'leakage',
                'reason': 'Post-churn or label-defining column (excluded to prevent data leakage).',
            })
            continue

        non_null_count = int(series.notna().sum())
        if non_null_count == 0:
            excluded_columns.append({
                'name': col_str,
                'category': 'unusable',
                'reason': 'Column is completely empty (100% missing values).',
            })
            continue

        unique_count = int(series.nunique(dropna=True))
        if unique_count <= 1:
            excluded_columns.append({
                'name': col_str,
                'category': 'unusable',
                'reason': 'Constant value across all records (zero variance).',
            })
            continue

        is_numeric = bool(pd.api.types.is_numeric_dtype(series))
        missing_pct = round(((row_count - non_null_count) / row_count) * 100.0, 2) if row_count > 0 else 0.0

        available_features.append({
            'name': col_str,
            'dtype': 'numeric' if is_numeric else 'categorical',
            'recommended': col_str in recommended_set,
            'required': col_str in required_set,
            'missing_pct': missing_pct,
            'unique_count': unique_count,
        })

    available_names = [f['name'] for f in available_features]
    if saved_selected_features is not None:
        saved_set = set(saved_selected_features)
        selected_features = [name for name in available_names if name in saved_set]
    else:
        selected_features = list(available_names)

    return {
        'available_features': available_features,
        'excluded_columns': excluded_columns,
        'selected_features': selected_features,
        'total_available': len(available_features),
        'total_selected': len(selected_features),
        'total_excluded': len(excluded_columns),
    }


def validate_selected_features(
    mapped_df,
    selected_features,
    target_column=None,
    industry_profile=None,
    extra_leakage_cols=None,
):
    """Validate manager-selected features against safe available features."""
    if not isinstance(selected_features, list) or len(selected_features) == 0:
        raise ValueError("Please select at least one predictive feature before training.")

    analysis = analyze_feature_candidates(
        mapped_df,
        target_column=target_column,
        industry_profile=industry_profile,
        extra_leakage_cols=extra_leakage_cols,
    )
    allowed_names = {f['name'] for f in analysis['available_features']}
    excluded_lookup = {e['name']: e['reason'] for e in analysis['excluded_columns']}

    cleaned_selection = []
    seen = set()
    for col in selected_features:
        col_str = str(col)
        if col_str in excluded_lookup:
            raise ValueError(f"Column '{col_str}' cannot be selected: {excluded_lookup[col_str]}")
        if col_str not in allowed_names:
            raise ValueError(f"Feature '{col_str}' is not present in the mapped dataset.")
        if col_str not in seen:
            seen.add(col_str)
            cleaned_selection.append(col_str)

    if not cleaned_selection:
        raise ValueError("At least one valid predictive feature must be selected.")

    return cleaned_selection, analysis
