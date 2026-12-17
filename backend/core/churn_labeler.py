import numpy as np
import pandas as pd

COMMON_POST_CHURN_LEAKAGE_COLUMNS = {
    'churn score',
    'churn reason',
    'churn label',
    'churn_date',
    'churn date',
    'cancellation_date',
    'cancellation date',
    'cancellation_reason',
    'cancellation reason',
    'account_closed_date',
    'account closed date',
    'deactivation_date',
    'deactivation reason',
}


class ChurnLabelError(ValueError):
    """Raised when churn target or churn rule configuration is invalid or unsafe."""


def exclude_leakage_columns(feature_columns, target_column, industry_profile=None, extra_leakage_cols=None):
    """
    Filter out target columns and post-churn leakage columns from predictive features.
    Returns (safe_features, excluded_leakage_columns).
    """
    leakage_names = set(COMMON_POST_CHURN_LEAKAGE_COLUMNS)
    if industry_profile is not None:
        for col in industry_profile.get_leakage_columns():
            leakage_names.add(str(col).strip().lower())
    if extra_leakage_cols:
        for col in extra_leakage_cols:
            leakage_names.add(str(col).strip().lower())

    target_norm = str(target_column).strip().lower() if target_column else None

    safe_features = []
    excluded = []
    for col in feature_columns:
        col_norm = str(col).strip().lower()
        if (target_norm and col_norm == target_norm) or (col_norm in leakage_names):
            excluded.append(col)
        else:
            safe_features.append(col)

    return safe_features, excluded


def generate_churn_labels(df, churn_config, industry_profile=None):
    """
    Generate binary churn labels (0/1) from a manager-confirmed configuration.
    Supports:
      A) mode='explicit': existing target column with explicit positive/negative classes
      B) mode='rule': industry-supported configurable business rule with manager confirmation
    Never fabricates labels or customer records.
    """
    if not isinstance(churn_config, dict):
        raise ChurnLabelError("churn_config must be a JSON object.")

    mode = churn_config.get('mode')
    if mode not in ('explicit', 'rule'):
        raise ChurnLabelError("churn_config['mode'] must be 'explicit' or 'rule'.")

    if mode == 'explicit':
        target_col = churn_config.get('target_column')
        if not target_col or target_col not in df.columns:
            raise ChurnLabelError(f"Target column '{target_col}' not found in dataset.")

        series = df[target_col]
        missing_count = int(series.isna().sum())
        if missing_count > 0:
            raise ChurnLabelError(
                f"Target column '{target_col}' has {missing_count} missing value(s). Churn labels cannot be fabricated."
            )

        pos_vals = churn_config.get('positive_values')
        neg_vals = churn_config.get('negative_values')

        unique_vals = set(series.tolist())
        if pos_vals is None or neg_vals is None:
            # Only allow implicit mapping for unambiguous binary {0, 1}
            if unique_vals == {0, 1}:
                pos_set = {1}
                neg_set = {0}
            else:
                raise ChurnLabelError(
                    f"Explicit positive_values and negative_values mapping is required for target column '{target_col}' (found values: {sorted(map(str, unique_vals))})."
                )
        else:
            pos_set = set(pos_vals)
            neg_set = set(neg_vals)
            if pos_set & neg_set:
                raise ChurnLabelError("positive_values and negative_values cannot overlap.")

        unmapped = [v for v in unique_vals if v not in pos_set and v not in neg_set]
        if unmapped:
            raise ChurnLabelError(
                f"Ambiguous or unmapped target value(s) in '{target_col}': {sorted(map(str, unmapped))}."
            )

        y = series.apply(lambda v: 1 if v in pos_set else 0).to_numpy(dtype=int)
        if len(np.unique(y)) < 2:
            raise ChurnLabelError(
                f"Target column '{target_col}' contains only one class after mapping; at least two classes are required."
            )

        return y, {
            'mode': 'explicit',
            'label_source': 'explicit',
            'target_column': target_col,
            'excluded_columns': [target_col],
        }

    # mode == 'rule'
    if churn_config.get('confirmed_by_manager') is not True:
        raise ChurnLabelError(
            "Rule-based churn labeling requires explicit manager confirmation ('confirmed_by_manager': true)."
        )

    rule_id = churn_config.get('rule_id')
    if not rule_id:
        raise ChurnLabelError("rule_id is required when mode='rule'.")

    if rule_id == 'auto_renew_false_only':
        raise ChurnLabelError(
            "auto_renew=False alone cannot be treated as confirmed churn."
        )

    if industry_profile is None:
        raise ChurnLabelError("An industry_profile is required for rule-based churn labeling.")

    supported_rules = {r['rule_id']: r for r in industry_profile.get_supported_churn_rules()}
    if rule_id not in supported_rules:
        raise ChurnLabelError(
            f"Rule '{rule_id}' is not supported for industry '{industry_profile.industry_id}'."
        )

    rule_def = supported_rules[rule_id]
    required_cols = rule_def.get('required_columns', [])
    missing_cols = [c for c in required_cols if c not in df.columns]
    if missing_cols:
        raise ChurnLabelError(
            f"Cannot generate churn labels for rule '{rule_id}': missing required source column(s): {', '.join(missing_cols)}."
        )

    if rule_def.get('rule_type') == 'inactivity_threshold':
        threshold = churn_config.get('threshold')
        if threshold is None or isinstance(threshold, bool):
            raise ChurnLabelError(
                f"An explicit numeric threshold must be configured and confirmed for rule '{rule_id}'."
            )
        try:
            threshold_val = float(threshold)
        except (TypeError, ValueError):
            raise ChurnLabelError(f"Threshold for rule '{rule_id}' must be a valid number.")
        if not np.isfinite(threshold_val) or threshold_val <= 0:
            raise ChurnLabelError(f"Threshold for rule '{rule_id}' must be greater than 0.")

        source_col = required_cols[0]
        numeric_series = pd.to_numeric(df[source_col], errors='coerce')
        if numeric_series.isna().any():
            raise ChurnLabelError(
                f"Source column '{source_col}' contains missing or non-numeric values; cannot derive churn labels."
            )

        y = (numeric_series >= threshold_val).astype(int).to_numpy()
        if len(np.unique(y)) < 2:
            raise ChurnLabelError(
                f"Configured rule '{rule_id}' with threshold {threshold_val} produced only one class."
            )

        return y, {
            'mode': 'rule',
            'label_source': 'rule_derived',
            'rule_id': rule_id,
            'threshold': threshold_val,
            'excluded_columns': list(required_cols),
        }

    if rule_def.get('rule_type') == 'status_or_expiry':
        status_col = required_cols[0]
        raw_status = df[status_col]
        if raw_status.isna().any():
            raise ChurnLabelError(
                f"Source column '{status_col}' contains missing values; cannot derive churn labels."
            )

        norm_status = raw_status.astype(str).str.strip().str.lower()
        churn_statuses = {'cancelled', 'canceled', 'expired', 'churned'}
        active_statuses = {'active', 'trial', 'paused', 'grace'}

        unknown = set(norm_status.unique()) - churn_statuses - active_statuses
        if unknown:
            raise ChurnLabelError(
                f"Unrecognized subscription_status value(s) in '{status_col}': {sorted(unknown)}."
            )

        y = norm_status.isin(churn_statuses).astype(int).to_numpy()
        if len(np.unique(y)) < 2:
            raise ChurnLabelError(
                f"Configured rule '{rule_id}' produced only one class."
            )

        return y, {
            'mode': 'rule',
            'label_source': 'rule_derived',
            'rule_id': rule_id,
            'excluded_columns': list(required_cols),
        }

    raise ChurnLabelError(f"Unsupported rule type for '{rule_id}'.")
