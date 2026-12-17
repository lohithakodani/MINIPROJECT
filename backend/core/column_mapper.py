import re


def _normalize_name(name):
    """Normalize a column name for case/punctuation-insensitive comparison."""
    return re.sub(r'[^a-z0-9]+', '', str(name).strip().lower())


def suggest_column_mapping(uploaded_columns, industry_profile):
    """
    Suggest mappings from uploaded column names to an industry's canonical fields.
    Detects ambiguous matches rather than guessing.
    """
    schema = industry_profile.get_schema()
    required_fields = (
        list(schema.get('categorical_fields', {}).keys())
        + list(schema.get('numeric_fields', []))
    )
    optional_fields = list(schema.get('optional_fields', []))
    all_canonical = required_fields + [f for f in optional_fields if f not in required_fields]
    aliases_map = industry_profile.get_field_aliases()

    # Build normalized lookup for each canonical field
    canonical_norm_sets = {}
    for field in all_canonical:
        norms = {_normalize_name(field)}
        for alias in aliases_map.get(field, []):
            norms.add(_normalize_name(alias))
        canonical_norm_sets[field] = norms

    # Score candidate matches: exact match (score 2) vs normalized/alias match (score 1)
    field_candidates = {field: [] for field in all_canonical}
    col_to_fields = {col: [] for col in uploaded_columns}

    for field in all_canonical:
        for col in uploaded_columns:
            score = 0
            if col == field:
                score = 3
            elif str(col).strip().lower() == field.lower():
                score = 2
            elif _normalize_name(col) in canonical_norm_sets[field]:
                score = 1

            if score > 0:
                field_candidates[field].append((col, score))
                col_to_fields[col].append((field, score))

    suggested = {}
    ambiguous = {}

    for field in all_canonical:
        cands = field_candidates[field]
        if not cands:
            suggested[field] = None
            continue

        top_score = max(s for _, s in cands)
        top_cols = [c for c, s in cands if s == top_score]

        if len(top_cols) > 1:
            suggested[field] = None
            ambiguous[field] = {
                'reason': 'Multiple uploaded columns match this field equally.',
                'candidates': top_cols,
            }
            continue

        chosen_col = top_cols[0]
        # Check if chosen_col also matches another canonical field at the same top score
        competing_fields = [
            f for f, s in col_to_fields[chosen_col]
            if s >= top_score and f != field
        ]
        if competing_fields:
            suggested[field] = None
            ambiguous[field] = {
                'reason': f"Uploaded column '{chosen_col}' matches multiple canonical fields.",
                'candidates': [chosen_col],
                'competing_fields': [field] + competing_fields,
            }
            continue

        suggested[field] = chosen_col

    mapped_uploaded = {v for v in suggested.values() if v is not None}
    unmapped_required = [f for f in required_fields if not suggested.get(f)]
    unmapped_optional = [f for f in optional_fields if not suggested.get(f)]
    unmapped_uploaded = [c for c in uploaded_columns if c not in mapped_uploaded]

    return {
        'suggested_mapping': suggested,
        'required_fields': required_fields,
        'optional_fields': optional_fields,
        'unmapped_required': unmapped_required,
        'unmapped_optional': unmapped_optional,
        'ambiguous': ambiguous,
        'unmapped_uploaded_columns': unmapped_uploaded,
        'requires_confirmation': True,
    }


def apply_column_mapping(df, confirmed_mapping):
    """
    Validate a manager-confirmed mapping and return a copy of df with
    mapped columns renamed to canonical field names.
    """
    if not isinstance(confirmed_mapping, dict):
        raise ValueError("Column mapping must be a JSON object.")

    used_uploaded = {}
    rename_map = {}

    for canonical_field, uploaded_col in confirmed_mapping.items():
        if not uploaded_col:
            continue
        if uploaded_col not in df.columns:
            raise ValueError(f"Mapped column '{uploaded_col}' not found in dataset.")
        if uploaded_col in used_uploaded:
            raise ValueError(
                f"Uploaded column '{uploaded_col}' cannot be mapped to both '{used_uploaded[uploaded_col]}' and '{canonical_field}'."
            )
        used_uploaded[uploaded_col] = canonical_field
        rename_map[uploaded_col] = canonical_field

    return df.rename(columns=rename_map).copy()
