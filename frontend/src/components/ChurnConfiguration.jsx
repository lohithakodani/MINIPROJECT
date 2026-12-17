import React, { useState, useEffect } from 'react';
import axios from 'axios';
import { ShieldAlert, CheckCircle2, Loader2, Info } from 'lucide-react';
import { ChartCard, StateNotice } from './ui/DesignSystem';

const ChurnConfiguration = ({
  datasetId,
  uploadedColumns,
  supportedRules,
  targetDetection,
  onChurnConfigured,
}) => {
  const [mode, setMode] = useState('explicit');
  const [targetColumn, setTargetColumn] = useState('');
  const [positiveValues, setPositiveValues] = useState('1');
  const [negativeValues, setNegativeValues] = useState('0');

  const [selectedRuleId, setSelectedRuleId] = useState('');
  const [threshold, setThreshold] = useState('');
  const [confirmedByManager, setConfirmedByManager] = useState(false);

  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState(null);
  const [configResult, setConfigResult] = useState(null);

  useEffect(() => {
    if (!targetDetection) return;
    if (targetDetection.recommended_target) {
      setTargetColumn(targetDetection.recommended_target);
      if (Array.isArray(targetDetection.positive_values) && targetDetection.positive_values.length > 0) {
        setPositiveValues(targetDetection.positive_values.map((v) => String(v)).join(', '));
      }
      if (Array.isArray(targetDetection.negative_values) && targetDetection.negative_values.length > 0) {
        setNegativeValues(targetDetection.negative_values.map((v) => String(v)).join(', '));
      }
    }
  }, [targetDetection]);

  useEffect(() => {
    if (supportedRules && supportedRules.length > 0 && !selectedRuleId) {
      setSelectedRuleId(supportedRules[0].rule_id);
      if (supportedRules[0].suggested_example_threshold) {
        setThreshold(String(supportedRules[0].suggested_example_threshold));
      }
    }
  }, [supportedRules, selectedRuleId]);

  const activeRule = (supportedRules || []).find((r) => r.rule_id === selectedRuleId);

  const parseClassList = (rawStr) =>
    rawStr
      .split(',')
      .map((s) => s.trim())
      .filter((s) => s !== '')
      .map((s) => {
        if (s === 'true' || s === 'True') return true;
        if (s === 'false' || s === 'False') return false;
        const n = Number(s);
        return Number.isFinite(n) && s !== '' ? n : s;
      });

  const handleSave = async () => {
    setErrorMsg(null);
    let payload;

    if (mode === 'explicit') {
      if (!targetColumn) {
        setErrorMsg('Please select an existing target column.');
        return;
      }
      const pos = parseClassList(positiveValues);
      const neg = parseClassList(negativeValues);
      if (pos.length === 0 || neg.length === 0) {
        setErrorMsg('Please specify both positive (churn) and negative (retained) values.');
        return;
      }
      payload = {
        mode: 'explicit',
        target_column: targetColumn,
        positive_values: pos,
        negative_values: neg,
      };
    } else {
      if (!selectedRuleId) {
        setErrorMsg('No supported business rule is selected.');
        return;
      }
      if (!confirmedByManager) {
        setErrorMsg('Manager confirmation is required before applying a rule-based churn definition.');
        return;
      }
      payload = {
        mode: 'rule',
        rule_id: selectedRuleId,
        confirmed_by_manager: true,
      };
      if (activeRule?.rule_type === 'inactivity_threshold') {
        const num = Number(threshold);
        if (!threshold || !Number.isFinite(num) || num <= 0) {
          setErrorMsg('Please enter a valid positive numeric threshold.');
          return;
        }
        payload.threshold = num;
      }
    }

    setSaving(true);
    try {
      const res = await axios.post(`/api/datasets/${datasetId}/churn-config`, payload);
      if (res.data?.status === 'success') {
        setConfigResult(res.data);
        onChurnConfigured(res.data);
      } else {
        throw new Error(res.data?.message || 'Failed to save churn configuration.');
      }
    } catch (err) {
      setErrorMsg(err?.response?.data?.message || err?.message || 'Churn configuration failed.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <ChartCard
      title="4. Configure Churn Definition"
      subtitle="Choose either an existing observed churn column or a manager-confirmed industry business rule."
      icon={ShieldAlert}
      className="space-y-4"
    >
      {/* Mode Switch */}
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => { setMode('explicit'); setErrorMsg(null); }}
          className={`px-4 py-2 rounded-xl text-xs font-semibold border transition-colors ${
            mode === 'explicit'
              ? 'bg-sky-500/15 border-sky-500/50 text-sky-300'
              : 'bg-slate-900/70 border-slate-800 text-slate-400 hover:text-slate-200 hover:border-slate-700'
          }`}
        >
          A. Existing Churn Target Column
        </button>
        <button
          type="button"
          onClick={() => { setMode('rule'); setErrorMsg(null); }}
          disabled={!supportedRules || supportedRules.length === 0}
          className={`px-4 py-2 rounded-xl text-xs font-semibold border transition-colors disabled:opacity-40 ${
            mode === 'rule'
              ? 'bg-sky-500/15 border-sky-500/50 text-sky-300'
              : 'bg-slate-900/70 border-slate-800 text-slate-400 hover:text-slate-200 hover:border-slate-700'
          }`}
        >
          B. Industry Business Rule
        </button>
      </div>

      {errorMsg && (
        <StateNotice
          tone="danger"
          title="Churn Configuration Error"
          message={errorMsg}
        />
      )}

      {mode === 'explicit' && targetDetection && (
        <div className="space-y-2">
          <StateNotice
            tone={
              targetDetection.status === 'detected'
                ? 'success'
                : targetDetection.status === 'ambiguous'
                ? 'warning'
                : 'info'
            }
            title={
              targetDetection.status === 'detected'
                ? 'Churn Target Auto-Detected'
                : targetDetection.status === 'ambiguous'
                ? 'Multiple Possible Targets Found — Please Confirm'
                : 'Manual Target Selection Required'
            }
            message={targetDetection.message}
          />
          {targetDetection.status === 'ambiguous' && Array.isArray(targetDetection.candidates) && (
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[11px] font-semibold text-slate-400">Detected Candidates:</span>
              {targetDetection.candidates.map((cand) => (
                <button
                  key={cand.column}
                  type="button"
                  onClick={() => {
                    setTargetColumn(cand.column);
                    setPositiveValues((cand.positive_values || []).map((v) => String(v)).join(', '));
                    setNegativeValues((cand.negative_values || []).map((v) => String(v)).join(', '));
                    setErrorMsg(null);
                  }}
                  className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold border cursor-pointer transition-colors ${
                    targetColumn === cand.column
                      ? 'bg-cyan-500/15 border-cyan-500/50 text-cyan-300'
                      : 'bg-slate-900/70 border-slate-800 text-slate-300 hover:border-slate-700'
                  }`}
                >
                  {cand.column} ({cand.sample_values?.join(' / ')})
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      {mode === 'explicit' ? (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div>
            <label className="block text-[11px] font-semibold text-slate-300 mb-1.5">Target Column</label>
            <select
              value={targetColumn}
              onChange={(e) => setTargetColumn(e.target.value)}
              className="rs-input w-full text-xs"
            >
              <option value="">-- Select Target Column --</option>
              {uploadedColumns.map((col) => (
                <option key={col} value={col}>{col}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[11px] font-semibold text-slate-300 mb-1.5">Positive Class (Churn = 1)</label>
            <input
              type="text"
              value={positiveValues}
              onChange={(e) => setPositiveValues(e.target.value)}
              placeholder="e.g. 1 or Yes"
              className="rs-input w-full text-xs"
            />
          </div>
          <div>
            <label className="block text-[11px] font-semibold text-slate-300 mb-1.5">Negative Class (Retained = 0)</label>
            <input
              type="text"
              value={negativeValues}
              onChange={(e) => setNegativeValues(e.target.value)}
              placeholder="e.g. 0 or No"
              className="rs-input w-full text-xs"
            />
          </div>
        </div>
      ) : (
        <div className="space-y-3">
          <div>
            <label className="block text-[11px] font-semibold text-slate-300 mb-1.5">Supported Industry Rule</label>
            <select
              value={selectedRuleId}
              onChange={(e) => setSelectedRuleId(e.target.value)}
              className="rs-input w-full text-xs"
            >
              {(supportedRules || []).map((r) => (
                <option key={r.rule_id} value={r.rule_id}>
                  {r.label}
                </option>
              ))}
            </select>
          </div>

          {activeRule?.rule_type === 'inactivity_threshold' && (
            <div className="max-w-xs">
              <label className="block text-[11px] font-semibold text-slate-300 mb-1.5">
                Inactivity Threshold (Days)
              </label>
              <input
                type="number"
                min="1"
                value={threshold}
                onChange={(e) => setThreshold(e.target.value)}
                className="rs-input w-full text-xs"
              />
            </div>
          )}

          {activeRule && (
            <div className="rs-surface-muted p-3.5 text-xs text-slate-300 space-y-1">
              <p className="font-semibold text-slate-100 flex items-center gap-1.5">
                <Info className="w-3.5 h-3.5 text-sky-400" />
                <span>Rule-Derived Labels & Leakage Protection</span>
              </p>
              <p>
                <span className="text-slate-400 font-medium">Source column(s) used:</span>{' '}
                <span className="text-slate-200">{(activeRule.required_columns || []).join(', ')}</span>
              </p>
              <p className="text-slate-400">
                These label-defining columns (along with post-churn leakage columns) will be automatically excluded from model training features.
              </p>
            </div>
          )}

          <label className="flex items-start space-x-2.5 text-xs text-slate-300 cursor-pointer pt-1">
            <input
              type="checkbox"
              checked={confirmedByManager}
              onChange={(e) => setConfirmedByManager(e.target.checked)}
              className="mt-0.5 rounded border-slate-700 bg-slate-900 text-sky-500 focus:ring-sky-500"
            />
            <span>
              I confirm this business rule and threshold as the churn definition for this dataset.
            </span>
          </label>
        </div>
      )}

      {configResult && (
        <div className="p-3.5 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-200 space-y-1">
          <p className="font-semibold text-emerald-300 flex items-center gap-1.5">
            <CheckCircle2 className="w-4 h-4 text-emerald-400" />
            <span>Churn Configuration Validated ({configResult.label_summary?.label_source})</span>
          </p>
          <p>
            <strong className="text-emerald-300">Class Distribution:</strong> Retained (0) = {configResult.class_distribution?.['0']}, Churned (1) = {configResult.class_distribution?.['1']}
          </p>
          <p>
            <strong className="text-emerald-300">Excluded Leakage Columns:</strong> {(configResult.excluded_leakage_columns || []).join(', ') || 'None'}
          </p>
        </div>
      )}

      <div className="flex justify-end pt-2 border-t border-slate-800/80">
        <button
          type="button"
          onClick={handleSave}
          disabled={saving}
          className="rs-btn-primary inline-flex items-center space-x-2 disabled:opacity-60"
        >
          {saving ? (
            <>
              <Loader2 className="w-4 h-4 animate-spin" />
              <span>Validating Labels...</span>
            </>
          ) : (
            <>
              <CheckCircle2 className="w-4 h-4" />
              <span>Save Churn Configuration</span>
            </>
          )}
        </button>
      </div>
    </ChartCard>
  );
};

export default ChurnConfiguration;
