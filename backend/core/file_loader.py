import csv
import os
import uuid
import numpy as np
import pandas as pd

ALLOWED_EXTENSIONS = {'.csv', '.xlsx', '.xls'}
MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024  # 25 MB


class FileLoadError(ValueError):
    """Raised when an uploaded file fails security, size, format, or parsing checks."""


def validate_file_extension(filename):
    """Validate that the filename has an allowed CSV or Excel extension."""
    if not filename or not isinstance(filename, str):
        raise FileLoadError("A valid filename is required.")
    _, ext = os.path.splitext(filename.strip().lower())
    if ext not in ALLOWED_EXTENSIONS:
        raise FileLoadError(
            f"Unsupported file type '{ext or 'none'}'. Allowed types: {', '.join(sorted(ALLOWED_EXTENSIONS))}."
        )
    return ext


def validate_file_size(size_bytes, max_bytes=MAX_FILE_SIZE_BYTES):
    """Validate that the uploaded file is non-empty and within the maximum allowed size."""
    if size_bytes <= 0:
        raise FileLoadError("Uploaded file is empty (0 bytes).")
    if size_bytes > max_bytes:
        max_mb = round(max_bytes / (1024 * 1024), 1)
        raise FileLoadError(f"File exceeds maximum allowed size of {max_mb} MB.")


def generate_safe_filename(ext):
    """Generate a random server-side filename, never trusting user-provided filenames."""
    clean_ext = ext.lower() if ext.startswith('.') else f".{ext.lower()}"
    if clean_ext not in ALLOWED_EXTENSIONS:
        raise FileLoadError(f"Unsupported extension '{clean_ext}'.")
    return f"{uuid.uuid4().hex}{clean_ext}"


def _detect_csv_duplicate_headers(file_path):
    """Read raw CSV header row to detect duplicate column names before pandas renames them."""
    for encoding in ('utf-8-sig', 'utf-8', 'latin1'):
        try:
            with open(file_path, 'r', encoding=encoding, newline='') as f:
                reader = csv.reader(f)
                header = next(reader, None)
                if header is None:
                    return []
                seen = set()
                dupes = []
                for col in header:
                    if col in seen and col not in dupes:
                        dupes.append(col)
                    seen.add(col)
                return dupes
        except UnicodeDecodeError:
            continue
        except Exception:
            return []
    return []


def load_dataframe_from_path(file_path):
    """
    Safely load a CSV or Excel file from a verified server-side path.
    Returns (df, duplicate_headers).
    """
    if not os.path.exists(file_path):
        raise FileLoadError("Dataset file not found on server.")

    _, ext = os.path.splitext(file_path.lower())
    duplicate_headers = []

    if ext == '.csv':
        duplicate_headers = _detect_csv_duplicate_headers(file_path)
        last_err = None
        for encoding in ('utf-8-sig', 'utf-8', 'latin1'):
            try:
                df = pd.read_csv(file_path, encoding=encoding)
                return df, duplicate_headers
            except UnicodeDecodeError as e:
                last_err = e
                continue
            except pd.errors.EmptyDataError:
                raise FileLoadError("Uploaded CSV file contains no data or headers.")
            except Exception as e:
                raise FileLoadError(f"Failed to parse CSV file: {str(e)}")
        raise FileLoadError(f"Unable to decode CSV file encoding: {str(last_err)}")

    if ext in ('.xlsx', '.xls'):
        try:
            engine = 'openpyxl' if ext == '.xlsx' else None
            df = pd.read_excel(file_path, engine=engine)
            # Check for pandas-suffixed duplicate Excel headers if any
            return df, duplicate_headers
        except Exception as e:
            raise FileLoadError(f"Failed to parse Excel file: {str(e)}")

    raise FileLoadError(f"Unsupported file extension '{ext}'.")


def _json_safe_value(val):
    if pd.isna(val):
        return None
    if isinstance(val, (np.integer,)):
        return int(val)
    if isinstance(val, (np.floating,)):
        return None if not np.isfinite(val) else float(val)
    if isinstance(val, (pd.Timestamp,)):
        return val.isoformat()
    return val


def inspect_dataframe(df, duplicate_headers=None):
    """Return structural metadata and a 5-row JSON-safe preview without modifying df."""
    columns_info = []
    for col in df.columns:
        series = df[col]
        missing_count = int(series.isna().sum())
        columns_info.append({
            'name': str(col),
            'dtype': str(series.dtype),
            'missing_count': missing_count,
            'unique_count': int(series.nunique(dropna=True)),
        })

    preview_rows = [
        {str(k): _json_safe_value(v) for k, v in row.items()}
        for row in df.head(5).to_dict(orient='records')
    ]

    return {
        'row_count': int(len(df)),
        'column_count': int(len(df.columns)),
        'columns': [str(c) for c in df.columns],
        'columns_info': columns_info,
        'duplicate_headers': duplicate_headers or [],
        'preview': preview_rows,
    }
