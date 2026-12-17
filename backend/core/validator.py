import pandas as pd


def validate_dataset(
    df,
    industry_profile=None,
    column_mapping=None,
    duplicate_headers=None,
    min_rows=20,
):
    """
    Validate an uploaded DataFrame without modifying it.
    Returns structured validation results with 'valid', 'errors', 'warnings', and 'stats'.
    """
    errors = []
    warnings = []

    if df is None or len(df.columns) == 0:
        return {
            'valid': False,
            'errors': ['Dataset has no columns.'],
            'warnings': [],
            'stats': {'row_count': 0, 'column_count': 0},
        }

    row_count = int(len(df))
    col_count = int(len(df.columns))

    if row_count == 0:
        errors.append('Dataset is empty (0 rows).')

    if duplicate_headers:
        errors.append(
            f"Duplicate column names detected: {', '.join(duplicate_headers)}."
        )

    # Check for completely empty columns
    empty_cols = [str(col) for col in df.columns if df[col].isna().all()]
    if empty_cols:
        errors.append(
            f"Completely empty columns detected: {', '.join(empty_cols)}."
        )

    # Check duplicate rows (warning only, do not mutate df)
    duplicate_rows = int(df.duplicated().sum()) if row_count > 0 else 0
    if duplicate_rows > 0:
        warnings.append(f"Dataset contains {duplicate_rows} duplicate row(s).")

    # Check minimum records for train/test split
    if 0 < row_count < min_rows:
        errors.append(
            f"Insufficient records ({row_count} rows). At least {min_rows} rows are required for reliable training and evaluation."
        )

    # Summarize missing values
    missing_by_col = {
        str(col): int(df[col].isna().sum())
        for col in df.columns
        if df[col].isna().sum() > 0
    }
    if missing_by_col:
        high_missing = [
            f"{col} ({cnt}/{row_count})"
            for col, cnt in missing_by_col.items()
            if row_count > 0 and (cnt / row_count) >= 0.5
        ]
        if high_missing:
            warnings.append(
                f"Columns with >=50% missing values: {', '.join(high_missing)}."
            )

    # Validate mapped fields if both industry_profile and column_mapping are provided
    if industry_profile is not None and column_mapping is not None:
        schema = industry_profile.get_schema()
        required_fields = (
            list(schema.get('categorical_fields', {}).keys())
            + list(schema.get('numeric_fields', []))
        )
        missing_mappings = [
            field for field in required_fields
            if not column_mapping.get(field)
        ]
        if missing_mappings:
            errors.append(
                f"Missing required mapped fields for {industry_profile.display_name}: {', '.join(missing_mappings)}."
            )

        # Verify mapped columns exist in df and check numeric parseability
        numeric_fields = set(schema.get('numeric_fields', []))
        for canonical_field, uploaded_col in column_mapping.items():
            if not uploaded_col:
                continue
            if uploaded_col not in df.columns:
                errors.append(
                    f"Mapped column '{uploaded_col}' for '{canonical_field}' does not exist in dataset."
                )
                continue
            if canonical_field in numeric_fields and row_count > 0:
                coerced = pd.to_numeric(df[uploaded_col], errors='coerce')
                non_numeric_count = int((coerced.isna() & df[uploaded_col].notna()).sum())
                if non_numeric_count == row_count:
                    errors.append(
                        f"Column '{uploaded_col}' mapped to numeric field '{canonical_field}' contains no valid numbers."
                    )
                elif non_numeric_count > 0:
                    warnings.append(
                        f"Column '{uploaded_col}' mapped to '{canonical_field}' has {non_numeric_count} non-numeric value(s)."
                    )

    return {
        'valid': len(errors) == 0,
        'errors': errors,
        'warnings': warnings,
        'stats': {
            'row_count': row_count,
            'column_count': col_count,
            'duplicate_rows': duplicate_rows,
            'empty_columns': empty_cols,
            'missing_by_column': missing_by_col,
        },
    }
