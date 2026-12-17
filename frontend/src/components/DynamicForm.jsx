import React, { useState, useEffect } from 'react';
import { Sparkles, RefreshCw } from 'lucide-react';
import { StateNotice } from './ui/DesignSystem';

const formatLabel = (field) =>
  field.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());

const DynamicForm = ({ schema, onSubmit, loading, errorMsg, onClearError }) => {
  const [values, setValues] = useState({});
  const [localError, setLocalError] = useState(null);

  const categoricalFields = schema?.categorical_fields || {};
  const numericFields = schema?.numeric_fields || [];
  const optionalFields = (schema?.optional_fields || []).filter(
    (f) => f !== 'customer_id' && f !== 'Customer ID'
  );

  useEffect(() => {
    const initial = { 'Customer ID': '' };
    Object.entries(categoricalFields).forEach(([field, options]) => {
      initial[field] = Array.isArray(options) && options.length > 0 ? String(options[0]) : '';
    });
    numericFields.forEach((field) => {
      initial[field] = '';
    });
    optionalFields.forEach((field) => {
      initial[field] = '';
    });
    setValues(initial);
    setLocalError(null);
  }, [schema?.industry_id]);

  const handleChange = (name, val) => {
    setLocalError(null);
    if (onClearError) onClearError();
    setValues((prev) => ({ ...prev, [name]: val }));
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    setLocalError(null);

    const missing = [];
    Object.keys(categoricalFields).forEach((field) => {
      if (values[field] === undefined || String(values[field]).trim() === '') {
        missing.push(formatLabel(field));
      }
    });
    numericFields.forEach((field) => {
      const raw = values[field];
      const num = Number(raw);
      if (raw === '' || raw === undefined || !Number.isFinite(num) || num < 0) {
        missing.push(formatLabel(field));
      }
    });

    if (missing.length > 0) {
      setLocalError(`Please provide valid non-negative values for: ${missing.join(', ')}`);
      return;
    }

    const payload = {};
    Object.keys(categoricalFields).forEach((field) => {
      payload[field] = values[field];
    });
    numericFields.forEach((field) => {
      payload[field] = Number(values[field]);
    });
    optionalFields.forEach((field) => {
      if (values[field] !== '' && values[field] !== undefined) {
        const num = Number(values[field]);
        payload[field] = Number.isFinite(num) ? num : values[field];
      }
    });

    const trimmedId = String(values['Customer ID'] || '').trim();
    onSubmit(payload, trimmedId || undefined);
  };

  const activeError = localError || errorMsg;

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <div className="border-b border-slate-800 pb-2.5">
        <h2 className="text-base font-semibold text-slate-100">
          {schema?.display_name || 'Customer'} Input
        </h2>
        <p className="text-[11px] text-slate-400 mt-0.5">
          Enter customer attributes matching the active {schema?.display_name || 'industry'} schema.
        </p>
      </div>

      {activeError && (
        <StateNotice
          tone="danger"
          title="Input Validation Error"
          message={activeError}
        />
      )}

      <div>
        <label className="block text-[11px] font-semibold text-slate-300 mb-1.5">
          Customer ID (Optional)
        </label>
        <input
          type="text"
          placeholder="e.g. CUST-1001"
          value={values['Customer ID'] || ''}
          onChange={(e) => handleChange('Customer ID', e.target.value)}
          className="rs-input w-full text-xs"
        />
      </div>

      {Object.keys(categoricalFields).length > 0 && (
        <div className="space-y-3 pt-3 border-t border-slate-800">
          <h3 className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider">
            Categorical Attributes
          </h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {Object.entries(categoricalFields).map(([field, options]) => (
              <div key={field}>
                <label className="block text-[11px] font-semibold text-slate-300 mb-1.5">
                  {formatLabel(field)}
                </label>
                <select
                  value={values[field] ?? ''}
                  onChange={(e) => handleChange(field, e.target.value)}
                  className="rs-input w-full text-xs"
                >
                  {(options || []).map((opt) => (
                    <option key={String(opt)} value={String(opt)}>
                      {String(opt)}
                    </option>
                  ))}
                </select>
              </div>
            ))}
          </div>
        </div>
      )}

      {numericFields.length > 0 && (
        <div className="space-y-3 pt-3 border-t border-slate-800">
          <h3 className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider">
            Required Metrics
          </h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {numericFields.map((field) => (
              <div key={field}>
                <label className="block text-[11px] font-semibold text-slate-300 mb-1.5">
                  {formatLabel(field)}
                </label>
                <input
                  type="number"
                  step="any"
                  min="0"
                  required
                  value={values[field] ?? ''}
                  onChange={(e) => handleChange(field, e.target.value)}
                  className="rs-input w-full text-xs"
                />
              </div>
            ))}
          </div>
        </div>
      )}

      {optionalFields.length > 0 && (
        <div className="space-y-3 pt-3 border-t border-slate-800">
          <h3 className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider">
            Optional Attributes
          </h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {optionalFields.map((field) => (
              <div key={field}>
                <label className="block text-[11px] font-semibold text-slate-300 mb-1.5">
                  {formatLabel(field)}
                </label>
                <input
                  type="text"
                  placeholder="Optional"
                  value={values[field] ?? ''}
                  onChange={(e) => handleChange(field, e.target.value)}
                  className="rs-input w-full text-xs"
                />
              </div>
            ))}
          </div>
        </div>
      )}

      <button
        type="submit"
        disabled={loading}
        className="rs-btn-primary w-full py-3 px-6 flex items-center justify-center space-x-2 disabled:opacity-60 mt-3"
      >
        {loading ? (
          <>
            <RefreshCw className="w-4 h-4 animate-spin" />
            <span>Computing AI Risk Model...</span>
          </>
        ) : (
          <>
            <Sparkles className="w-4 h-4" />
            <span>Predict Customer Risk</span>
          </>
        )}
      </button>
    </form>
  );
};

export default DynamicForm;
