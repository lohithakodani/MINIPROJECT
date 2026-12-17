import React, { useState, useEffect } from 'react';
import axios from 'axios';
import { CheckCircle2, Loader2, Link2 } from 'lucide-react';
import { ChartCard, StateNotice, StatusBadge } from './ui/DesignSystem';

const ColumnMapperTable = ({
  datasetId,
  uploadedColumns,
  mappingSuggestion,
  onMappingConfirmed,
}) => {
  const [mapping, setMapping] = useState({});
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState(null);

  useEffect(() => {
    if (mappingSuggestion?.suggested_mapping) {
      setMapping({ ...mappingSuggestion.suggested_mapping });
    }
  }, [mappingSuggestion]);

  if (!mappingSuggestion) return null;

  const requiredFields = mappingSuggestion.required_fields || [];
  const optionalFields = mappingSuggestion.optional_fields || [];
  const allFields = [
    ...requiredFields.map((f) => ({ name: f, required: true })),
    ...optionalFields
      .filter((f) => !requiredFields.includes(f))
      .map((f) => ({ name: f, required: false })),
  ];
  const ambiguousMap = mappingSuggestion.ambiguous || {};

  // Check duplicate assignments
  const usedCols = {};
  const duplicateCols = new Set();
  Object.entries(mapping).forEach(([field, col]) => {
    if (!col) return;
    if (usedCols[col]) {
      duplicateCols.add(col);
    } else {
      usedCols[col] = field;
    }
  });

  const missingRequired = requiredFields.filter((f) => !mapping[f]);
  const unresolvedAmbiguous = Object.keys(ambiguousMap).filter((f) => !mapping[f] && requiredFields.includes(f));

  const handleSelectChange = (canonicalField, uploadedCol) => {
    setErrorMsg(null);
    setMapping((prev) => ({
      ...prev,
      [canonicalField]: uploadedCol || null,
    }));
  };

  const handleConfirm = async () => {
    setErrorMsg(null);
    if (duplicateCols.size > 0) {
      setErrorMsg(`Duplicate column assignment detected: ${Array.from(duplicateCols).join(', ')}. Each uploaded column may only map to one field.`);
      return;
    }
    if (missingRequired.length > 0) {
      setErrorMsg(`Please map all required fields before confirming: ${missingRequired.join(', ')}`);
      return;
    }

    setSaving(true);
    try {
      const res = await axios.post(`/api/datasets/${datasetId}/mapping`, {
        column_mapping: mapping,
      });
      if (res.data?.status === 'success') {
        onMappingConfirmed(res.data);
      } else {
        throw new Error(res.data?.message || 'Failed to save column mapping.');
      }
    } catch (err) {
      setErrorMsg(err?.response?.data?.message || err?.message || 'Mapping confirmation failed.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <ChartCard
      title="3. Confirm Column Mapping"
      subtitle="Review auto-suggested matches and resolve any ambiguous or unmapped fields."
      icon={Link2}
      action={
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge tone={missingRequired.length > 0 ? 'warning' : 'success'}>
            Required Missing: {missingRequired.length}
          </StatusBadge>
          {Object.keys(ambiguousMap).length > 0 && (
            <StatusBadge tone="warning">
              Ambiguous: {Object.keys(ambiguousMap).length}
            </StatusBadge>
          )}
        </div>
      }
      className="space-y-4"
    >
      {errorMsg && (
        <StateNotice
          tone="danger"
          title="Mapping Validation Error"
          message={errorMsg}
        />
      )}

      {unresolvedAmbiguous.length > 0 && (
        <StateNotice
          tone="warning"
          title="Ambiguous Column Matches"
          message={`Ambiguous matches detected for: ${unresolvedAmbiguous.join(', ')}. Please select the exact column manually.`}
        />
      )}

      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-slate-800 text-slate-400 font-semibold uppercase tracking-wider">
              <th className="py-2.5 px-3">Canonical Field</th>
              <th className="py-2.5 px-3">Requirement</th>
              <th className="py-2.5 px-3">Match Status</th>
              <th className="py-2.5 px-3">Uploaded Column</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {allFields.map(({ name, required }) => {
              const currentVal = mapping[name] || '';
              const isAmbiguous = Boolean(ambiguousMap[name]);
              const isDup = currentVal && duplicateCols.has(currentVal);
              const suggestedVal = mappingSuggestion.suggested_mapping?.[name];

              return (
                <tr key={name} className="hover:bg-slate-900/50 transition-colors">
                  <td className="py-2.5 px-3 font-medium text-slate-200">{name}</td>
                  <td className="py-2.5 px-3">
                    <StatusBadge tone={required ? 'info' : 'neutral'}>
                      {required ? 'Required' : 'Optional'}
                    </StatusBadge>
                  </td>
                  <td className="py-2.5 px-3">
                    {isDup ? (
                      <StatusBadge tone="danger">Duplicate</StatusBadge>
                    ) : isAmbiguous && !currentVal ? (
                      <StatusBadge tone="warning">
                        Ambiguous ({ambiguousMap[name].candidates?.join(', ')})
                      </StatusBadge>
                    ) : currentVal && currentVal === suggestedVal ? (
                      <StatusBadge tone="success">Auto-matched</StatusBadge>
                    ) : currentVal ? (
                      <StatusBadge tone="info">Manual</StatusBadge>
                    ) : (
                      <span className="text-slate-500">Unmapped</span>
                    )}
                  </td>
                  <td className="py-2.5 px-3">
                    <select
                      value={currentVal}
                      onChange={(e) => handleSelectChange(name, e.target.value)}
                      className={`rs-input w-full max-w-xs py-1.5 text-xs ${
                        isDup
                          ? 'border-rose-500/60 text-rose-300'
                          : isAmbiguous && !currentVal
                          ? 'border-amber-500/60 text-amber-200'
                          : ''
                      }`}
                    >
                      <option value="">-- Leave Unmapped --</option>
                      {uploadedColumns.map((col) => (
                        <option key={col} value={col}>
                          {col}
                        </option>
                      ))}
                    </select>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="flex items-center justify-end pt-2 border-t border-slate-800/80">
        <button
          type="button"
          onClick={handleConfirm}
          disabled={saving}
          className="rs-btn-primary inline-flex items-center space-x-2 disabled:opacity-60"
        >
          {saving ? (
            <>
              <Loader2 className="w-4 h-4 animate-spin" />
              <span>Validating Mapping...</span>
            </>
          ) : (
            <>
              <CheckCircle2 className="w-4 h-4" />
              <span>Confirm Mapping & Re-Validate</span>
            </>
          )}
        </button>
      </div>
    </ChartCard>
  );
};

export default ColumnMapperTable;
