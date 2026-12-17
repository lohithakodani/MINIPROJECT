import React, { useState, useEffect, useMemo } from 'react';
import axios from 'axios';
import {
  CheckCircle2,
  Filter,
  Loader2,
  Search,
  ShieldOff,
  SlidersHorizontal,
  Sparkles,
} from 'lucide-react';
import { ChartCard, StateNotice, StatusBadge } from './ui/DesignSystem';

const CATEGORY_LABELS = {
  identifier: 'Identifier',
  target: 'Churn Target',
  leakage: 'Target Leakage',
  duplicate: 'Duplicate',
  unusable: 'Unusable',
};

const FeatureSelector = ({
  datasetId,
  churnConfigured,
  initialAnalysis,
  onFeaturesConfirmed,
}) => {
  const [availableFeatures, setAvailableFeatures] = useState([]);
  const [excludedColumns, setExcludedColumns] = useState([]);
  const [selectedFeatures, setSelectedFeatures] = useState([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState(null);
  const [confirmedSummary, setConfirmedSummary] = useState(null);

  useEffect(() => {
    if (!datasetId || !churnConfigured) return;

    if (initialAnalysis) {
      setAvailableFeatures(initialAnalysis.available_features || []);
      setExcludedColumns(initialAnalysis.excluded_columns || []);
      setSelectedFeatures(initialAnalysis.selected_features || []);
      setConfirmedSummary(null);
      return;
    }

    const loadFeatures = async () => {
      setLoading(true);
      setErrorMsg(null);
      try {
        const res = await axios.get(`/api/datasets/${datasetId}/features`);
        if (res.data?.status === 'success') {
          setAvailableFeatures(res.data.available_features || []);
          setExcludedColumns(res.data.excluded_columns || []);
          setSelectedFeatures(res.data.selected_features || []);
        } else {
          setErrorMsg(res.data?.message || 'Failed to load feature candidates.');
        }
      } catch (err) {
        setErrorMsg(err?.response?.data?.message || err?.message || 'Unable to load feature candidates.');
      } finally {
        setLoading(false);
      }
    };
    loadFeatures();
  }, [datasetId, churnConfigured, initialAnalysis]);

  const filteredFeatures = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return availableFeatures;
    return availableFeatures.filter((f) => f.name.toLowerCase().includes(q));
  }, [availableFeatures, searchQuery]);

  const selectedSet = useMemo(() => new Set(selectedFeatures), [selectedFeatures]);

  const toggleFeature = (name) => {
    setErrorMsg(null);
    setConfirmedSummary(null);
    setSelectedFeatures((prev) =>
      prev.includes(name) ? prev.filter((item) => item !== name) : [...prev, name]
    );
  };

  const handleSelectAll = () => {
    setErrorMsg(null);
    setConfirmedSummary(null);
    setSelectedFeatures(availableFeatures.map((f) => f.name));
  };

  const handleDeselectOptional = () => {
    setErrorMsg(null);
    setConfirmedSummary(null);
    const requiredOnly = availableFeatures.filter((f) => f.required).map((f) => f.name);
    setSelectedFeatures(
      requiredOnly.length > 0
        ? requiredOnly
        : availableFeatures.filter((f) => f.recommended).map((f) => f.name)
    );
  };

  const handleSelectRecommended = () => {
    setErrorMsg(null);
    setConfirmedSummary(null);
    const rec = availableFeatures.filter((f) => f.recommended).map((f) => f.name);
    setSelectedFeatures(rec.length > 0 ? rec : availableFeatures.map((f) => f.name));
  };

  const handleConfirm = async () => {
    setErrorMsg(null);
    if (selectedFeatures.length === 0) {
      setErrorMsg('Please select at least one predictive feature before training.');
      return;
    }
    setSaving(true);
    try {
      const res = await axios.post(`/api/datasets/${datasetId}/features`, {
        selected_features: selectedFeatures,
      });
      if (res.data?.status === 'success') {
        setConfirmedSummary(res.data);
        if (onFeaturesConfirmed) onFeaturesConfirmed(res.data);
      } else {
        setErrorMsg(res.data?.message || 'Failed to save feature selection.');
      }
    } catch (err) {
      setErrorMsg(err?.response?.data?.message || err?.message || 'Failed to confirm features.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <ChartCard
      title="5. Select Predictive Features"
      subtitle="Choose which safe, non-leakage features to include in model training and prediction."
      icon={SlidersHorizontal}
      action={
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge tone="info">
            {selectedFeatures.length} / {availableFeatures.length} Selected
          </StatusBadge>
          {excludedColumns.length > 0 && (
            <StatusBadge tone="warning">
              {excludedColumns.length} Excluded
            </StatusBadge>
          )}
        </div>
      }
      className="space-y-4"
    >
      {!churnConfigured ? (
        <StateNotice
          tone="info"
          message="Confirm the Churn Definition above so target and leakage columns can be automatically excluded before feature selection."
        />
      ) : loading ? (
        <div className="py-8 flex items-center justify-center gap-2.5 text-slate-400 text-xs">
          <Loader2 className="w-4 h-4 animate-spin text-cyan-400" />
          <span>Analyzing predictive features and leakage exclusions...</span>
        </div>
      ) : (
        <div className="space-y-4">
          {errorMsg && (
            <StateNotice tone="danger" title="Feature Selection Error" message={errorMsg} />
          )}

          {/* Controls */}
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
            <div className="relative w-full sm:w-64">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search available features..."
                className="rs-input pl-9 pr-3 py-1.5 text-xs"
              />
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button type="button" onClick={handleSelectAll} className="rs-btn-secondary py-1.5 px-3 text-[11px]">
                Select All
              </button>
              <button type="button" onClick={handleSelectRecommended} className="rs-btn-secondary py-1.5 px-3 text-[11px]">
                <Sparkles className="w-3 h-3 text-cyan-400" />
                <span>Recommended</span>
              </button>
              <button type="button" onClick={handleDeselectOptional} className="rs-btn-secondary py-1.5 px-3 text-[11px]">
                <Filter className="w-3 h-3 text-slate-400" />
                <span>Deselect Optional</span>
              </button>
            </div>
          </div>

          {/* Available Features Grid */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5 max-h-80 overflow-y-auto pr-1">
            {filteredFeatures.map((feat) => {
              const checked = selectedSet.has(feat.name);
              return (
                <label
                  key={feat.name}
                  className={`flex items-start gap-2.5 p-3 rounded-xl border cursor-pointer transition-colors ${
                    checked
                      ? 'bg-cyan-500/8 border-cyan-500/35 text-slate-100'
                      : 'bg-slate-900/50 border-slate-800 text-slate-400 hover:border-slate-700'
                  }`}
                >
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() => toggleFeature(feat.name)}
                    className="mt-0.5 rounded border-slate-700 bg-slate-900 text-cyan-500 focus:ring-cyan-500"
                  />
                  <div className="min-w-0 flex-1 space-y-1">
                    <div className="flex items-center justify-between gap-1.5">
                      <span className="text-xs font-semibold truncate">{feat.name}</span>
                      <span className="text-[10px] font-mono text-slate-400 uppercase shrink-0">
                        {feat.dtype}
                      </span>
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      {feat.recommended && (
                        <StatusBadge tone="info">Recommended</StatusBadge>
                      )}
                      {feat.required && (
                        <StatusBadge tone="neutral">Core Schema</StatusBadge>
                      )}
                      {feat.missing_pct > 0 && (
                        <span className="text-[10px] text-amber-300">
                          {feat.missing_pct}% missing
                        </span>
                      )}
                    </div>
                  </div>
                </label>
              );
            })}
          </div>

          {/* Automatically Excluded Columns */}
          {excludedColumns.length > 0 && (
            <div className="rs-surface-muted p-4 rounded-xl space-y-2.5">
              <p className="text-xs font-semibold text-slate-200 flex items-center gap-1.5">
                <ShieldOff className="w-3.5 h-3.5 text-amber-400" />
                <span>Automatically Excluded Columns ({excludedColumns.length})</span>
              </p>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                {excludedColumns.map((col) => (
                  <div
                    key={col.name}
                    className="p-2.5 rounded-lg bg-slate-950/60 border border-slate-800/80 text-[11px] flex items-start justify-between gap-2"
                  >
                    <div className="min-w-0">
                      <span className="font-semibold text-slate-200">{col.name}</span>
                      <p className="text-slate-400 mt-0.5">{col.reason}</p>
                    </div>
                    <StatusBadge tone="warning">
                      {CATEGORY_LABELS[col.category] || 'Excluded'}
                    </StatusBadge>
                  </div>
                ))}
              </div>
            </div>
          )}

          {confirmedSummary && (
            <div className="p-3.5 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-200 space-y-1">
              <p className="font-semibold text-emerald-300 flex items-center gap-1.5">
                <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                <span>
                  {confirmedSummary.total_selected} Predictive Feature(s) Confirmed for Training
                </span>
              </p>
              <p className="text-emerald-200/90">
                Selected: {(confirmedSummary.selected_features || []).join(', ')}
              </p>
            </div>
          )}

          <div className="flex justify-end pt-2 border-t border-slate-800/80">
            <button
              type="button"
              onClick={handleConfirm}
              disabled={saving || selectedFeatures.length === 0}
              className="rs-btn-primary disabled:opacity-60"
            >
              {saving ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>Confirming Features...</span>
                </>
              ) : (
                <>
                  <CheckCircle2 className="w-4 h-4" />
                  <span>Confirm Selected Features ({selectedFeatures.length})</span>
                </>
              )}
            </button>
          </div>
        </div>
      )}
    </ChartCard>
  );
};

export default FeatureSelector;
