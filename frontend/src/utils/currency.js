export const DEFAULT_REPORTING_CURRENCY = 'INR';

/**
 * Format a numeric monetary value in Indian Rupees (INR ₹) using Indian
 * lakh/crore grouping (en-IN), e.g. ₹1,25,000.00 or ₹1,41,67,223.51.
 */
export function formatINR(amount, digits = 2) {
  if (amount == null || amount === '' || !Number.isFinite(Number(amount))) {
    return 'N/A';
  }
  const formatted = Number(amount).toLocaleString('en-IN', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
  return `₹${formatted}`;
}

/**
 * Determine whether the provided currency code or currency_context object
 * has completed INR conversion and is ready to display INR (₹) values.
 */
export function isInrReady(currencyOrContext) {
  if (!currencyOrContext) return false;
  if (typeof currencyOrContext === 'string') {
    return currencyOrContext.trim().toUpperCase() === 'INR';
  }
  if (typeof currencyOrContext === 'object') {
    const displayCur = currencyOrContext.display_currency || currencyOrContext.currency;
    return String(displayCur || '').trim().toUpperCase() === 'INR';
  }
  return false;
}

/**
 * Centralized mandatory INR-only reporting formatter.
 * Never displays '$' or 'USD'. If INR conversion has not yet occurred,
 * returns an explicit pending indicator instead of a dollar-denominated figure.
 */
export function formatReportingMoney(amount, currencyOrContext, digits = 2) {
  if (amount == null || amount === '' || !Number.isFinite(Number(amount))) {
    return 'N/A';
  }
  if (!isInrReady(currencyOrContext)) {
    return 'INR Pending';
  }
  return formatINR(amount, digits);
}

/**
 * PDF-safe INR formatter (uses 'INR ' prefix for built-in PDF fonts where the
 * Unicode ₹ glyph may not be embedded, while never displaying '$' or 'USD').
 */
export function formatPdfINR(amount, currencyOrContext, digits = 2) {
  if (amount == null || amount === '' || !Number.isFinite(Number(amount))) {
    return 'N/A';
  }
  if (!isInrReady(currencyOrContext)) {
    return 'INR conversion pending';
  }
  const formatted = Number(amount).toLocaleString('en-IN', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
  return `INR ${formatted}`;
}
