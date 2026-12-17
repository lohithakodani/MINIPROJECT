import React, { useState, useEffect } from 'react';
import axios from 'axios';
import {
  ArrowRight,
  CheckCircle2,
  Cpu,
  Database,
  FileSpreadsheet,
  Loader2,
  RotateCcw,
  Upload,
} from 'lucide-react';
import IndustrySelector from '../components/IndustrySelector';
import ColumnMapperTable from '../components/ColumnMapperTable';
import ChurnConfiguration from '../components/ChurnConfiguration';
import FeatureSelector from '../components/FeatureSelector';
import {
  ChartCard,
  KpiCard,
  PageHeader,
  StateNotice,
  StatusBadge,
} from '../components/ui/DesignSystem';

const DatasetSetup = ({
  activeDataset,
  onDatasetTrained,
  onResetToDefaultTelco,
  onNavigate,
}) => {
  const [industries, setIndustries] = useState([]);
  const [industriesLoading, setIndustriesLoading] = useState(true);
  const [industriesError, setIndustriesError] = useState(null);

  const [selectedIndustry, setSelectedIndustry] = useState(
    activeDataset?.mode === 'custom' ? activeDataset.industry : 'telco'
  );
  const [industrySchema, setIndustrySchema] = useState(null);
  const [schemaLoading, setSchemaLoading] = useState(false);

  const [selectedFile, setSelectedFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState(null);
  const [uploadResult, setUploadResult] = useState(null);

  const [mappingConfirmed, setMappingConfirmed] = useState(false);
  const [validationState, setValidationState] = useState(null);
  const [targetDetection, setTargetDetection] = useState(null);
  const [churnConfigured, setChurnConfigured] = useState(false);
  const [churnSummary, setChurnSummary] = useState(null);
  const [featuresConfirmed, setFeaturesConfirmed] = useState(false);
  const [featureSummary, setFeatureSummary] = useState(null);

  const [selectionMetric, setSelectionMetric] = useState('roc_auc');
  const [training, setTraining] = useState(false);
  const [trainError, setTrainError] = useState(null);
  const [trainResult, setTrainResult] = useState(null);

  useEffect(() => {
    const loadIndustries = async () => {
      try {
        const res = await axios.get('/api/industries');
        if (res.data?.status === 'success') {
          setIndustries(res.data.industries || []);
        } else {
          throw new Error(res.data?.message || 'Failed to load industries.');
        }
      } catch (err) {
        setIndustriesError(err?.response?.data?.message || err?.message || 'Unable to load industries.');
      } finally {
        setIndustriesLoading(false);
      }
    };
    loadIndustries();
  }, []);

  useEffect(() => {
    if (!selectedIndustry) return;
    const loadSchema = async () => {
      setSchemaLoading(true);
      try {
        const res = await axios.get(`/api/industries/${selectedIndustry}/schema`);
        if (res.data?.status === 'success') {
          setIndustrySchema(res.data);
        }
      } catch (err) {
        console.error('Failed to load schema:', err);
      } finally {
        setSchemaLoading(false);
      }
    };
    loadSchema();
  }, [selectedIndustry]);

  const handleIndustrySelect = (indId) => {
    setSelectedIndustry(indId);
    setUploadResult(null);
    setUploadError(null);
    setMappingConfirmed(false);
    setValidationState(null);
    setTargetDetection(null);
    setChurnConfigured(false);
    setChurnSummary(null);
    setFeaturesConfirmed(false);
    setFeatureSummary(null);
    setTrainResult(null);
    setTrainError(null);
  };

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!selectedFile) {
      setUploadError('Please select a CSV or Excel (.xlsx, .xls) file.');
      return;
    }

    setUploading(true);
    setUploadError(null);
    setTrainResult(null);
    setTrainError(null);
    setMappingConfirmed(false);
    setTargetDetection(null);
    setChurnConfigured(false);
    setChurnSummary(null);
    setFeaturesConfirmed(false);
    setFeatureSummary(null);

    try {
      const formData = new FormData();
      formData.append('industry', selectedIndustry);
      formData.append('file', selectedFile);

      const res = await axios.post('/api/datasets/upload', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });

      if (res.data?.status === 'success') {
        setUploadResult(res.data);
        setValidationState(res.data.validation);
        setTargetDetection(res.data.target_detection || null);
      } else {
        throw new Error(res.data?.message || 'Upload failed.');
      }
    } catch (err) {
      setUploadError(err?.response?.data?.message || err?.message || 'Dataset upload failed.');
    } finally {
      setUploading(false);
    }
  };

  const handleMappingConfirmed = (mapRes) => {
    setMappingConfirmed(true);
    setValidationState(mapRes.validation);
    if (mapRes.target_detection) {
      setTargetDetection(mapRes.target_detection);
    }
  };

  const handleChurnConfigured = (cfgRes) => {
    setChurnConfigured(true);
    setChurnSummary(cfgRes || null);
    setFeaturesConfirmed(false);
    setFeatureSummary(null);
  };

  const handleFeaturesConfirmed = (featRes) => {
    setFeaturesConfirmed(true);
    setFeatureSummary(featRes || null);
  };

  const handleTrain = async () => {
    if (!uploadResult?.dataset_id || training) return;
    setTraining(true);
    setTrainError(null);

    try {
      const res = await axios.post(`/api/datasets/${uploadResult.dataset_id}/train`, {
        selection_metric: selectionMetric,
      });

      if (res.data?.status === 'success') {
        setTrainResult(res.data);
        const indObj = industries.find((i) => i.industry_id === selectedIndustry);
        onDatasetTrained({
          mode: 'custom',
          industry: selectedIndustry,
          industryName: indObj?.display_name || selectedIndustry,
          datasetId: uploadResult.dataset_id,
          filename: selectedFile?.name || uploadResult.dataset_id,
          isTrained: true,
        });
      } else {
        throw new Error(res.data?.message || 'Training failed.');
      }
    } catch (err) {
      setTrainError(err?.response?.data?.message || err?.message || 'Model training failed.');
    } finally {
      setTraining(false);
    }
  };

  const canTrain = Boolean(
    uploadResult?.dataset_id &&
      mappingConfirmed &&
      validationState?.valid &&
      churnConfigured &&
      featuresConfirmed &&
      !training
  );

  const previewCols = uploadResult?.inspection?.columns || [];
  const previewRows = uploadResult?.inspection?.preview || [];
  const missingByCol = validationState?.stats?.missing_by_column || {};
  const totalMissing = Object.values(missingByCol).reduce((acc, v) => acc + Number(v || 0), 0);
  const duplicateRows = validationState?.stats?.duplicate_rows ?? null;

  const steps = [
    { id: 1, label: 'Industry', done: Boolean(selectedIndustry) },
    { id: 2, label: 'Upload & Validate', done: Boolean(uploadResult?.dataset_id) },
    { id: 3, label: 'Column Mapping', done: mappingConfirmed },
    { id: 4, label: 'Churn Definition', done: churnConfigured },
    { id: 5, label: 'Feature Selection', done: featuresConfirmed },
    { id: 6, label: 'Model Training', done: Boolean(trainResult) },
  ];

  return (
    <div className="max-w-7xl mx-auto space-y-6 pb-12">
      <PageHeader
        eyebrow="Multi-Industry Onboarding"
        title="Dataset Setup & Model Training"
        subtitle="Select an industry, upload CSV/Excel data, validate columns and churn definitions, and train an isolated dataset-specific model."
        badges={
          <>
            <StatusBadge variant="info">
              <Database className="w-3 h-3" />
              Active: {activeDataset?.mode === 'custom' ? `${activeDataset.industryName} (${activeDataset.datasetId})` : 'IBM Telco (Default)'}
            </StatusBadge>
            <StatusBadge variant="neutral">Supported: CSV, XLSX, XLS</StatusBadge>
          </>
        }
        actions={
          <button type="button" onClick={onResetToDefaultTelco} className="rs-btn-secondary">
            <RotateCcw className="w-3.5 h-3.5 text-cyan-400" />
            <span>Use Default IBM Telco</span>
          </button>
        }
      />

      {/* Step-by-Step Progress Indicator (reflects actual backend-confirmed milestones) */}
      <div className="rs-surface rounded-2xl p-4">
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5">
          {steps.map((st) => (
            <div
              key={st.id}
              className={`p-3 rounded-xl border text-xs flex items-center gap-2 ${
                st.done
                  ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300'
                  : 'bg-slate-900/70 border-slate-800 text-slate-400'
              }`}
            >
              <span
                className={`w-5 h-5 rounded-full text-[10px] font-bold flex items-center justify-center shrink-0 ${
                  st.done ? 'bg-emerald-500 text-slate-950' : 'bg-slate-800 text-slate-400'
                }`}
              >
                {st.done ? '✓' : st.id}
              </span>
              <span className="font-semibold truncate">{st.label}</span>
            </div>
          ))}
        </div>
      </div>

      {/* 1. INDUSTRY SELECTION */}
      <IndustrySelector
        industries={industries}
        loading={industriesLoading}
        error={industriesError}
        selectedIndustry={selectedIndustry}
        onSelectIndustry={handleIndustrySelect}
        schemaLoading={schemaLoading}
      />

      {/* 2. DATASET UPLOAD & VALIDATION */}
      <ChartCard
        title="2. Upload & Validate Dataset"
        subtitle={
          industrySchema?.schema?.financial_notes ||
          'Upload a CSV or Excel (.xlsx, .xls) file for isolated validation and preview.'
        }
        badge={<StatusBadge variant="info"><Upload className="w-3 h-3" />CSV / XLSX / XLS</StatusBadge>}
      >
        <form onSubmit={handleUpload} className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3">
          <input
            type="file"
            accept=".csv,.xlsx,.xls"
            onChange={(e) => {
              setSelectedFile(e.target.files?.[0] || null);
              setUploadError(null);
            }}
            className="flex-1 text-xs text-slate-200 file:mr-3 file:py-2 file:px-4 file:rounded-xl file:border-0 file:text-xs file:font-bold file:bg-cyan-500/15 file:text-cyan-300 hover:file:bg-cyan-500/25 border border-slate-700/80 rounded-xl p-1.5 bg-slate-950/80"
          />
          <button type="submit" disabled={uploading || !selectedFile} className="rs-btn-primary">
            {uploading ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                <span>Uploading &amp; Inspecting...</span>
              </>
            ) : (
              <>
                <FileSpreadsheet className="w-4 h-4" />
                <span>Upload &amp; Validate</span>
              </>
            )}
          </button>
        </form>

        {uploadError && <StateNotice type="error" title="Upload Failed" message={uploadError} />}

        {uploadResult && (
          <div className="space-y-4 pt-2">
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
              <KpiCard label="Dataset ID" value={uploadResult.dataset_id} accent="cyan" />
              <KpiCard label="Records" value={uploadResult.inspection?.row_count?.toLocaleString() ?? 'N/A'} accent="blue" />
              <KpiCard label="Columns" value={uploadResult.inspection?.column_count ?? 'N/A'} accent="violet" />
              <KpiCard label="Missing Cells" value={totalMissing.toLocaleString()} accent={totalMissing > 0 ? 'amber' : 'emerald'} />
              <KpiCard label="Duplicate Rows" value={duplicateRows != null ? duplicateRows.toLocaleString() : 'N/A'} accent={duplicateRows > 0 ? 'amber' : 'emerald'} />
            </div>

            {validationState?.errors?.length > 0 && (
              <StateNotice
                type="error"
                title="Validation Errors"
                message={validationState.errors.join(' • ')}
              />
            )}

            {validationState?.warnings?.length > 0 && (
              <StateNotice
                type="warning"
                title="Data-Quality Warnings"
                message={validationState.warnings.join(' • ')}
              />
            )}

            {previewRows.length > 0 && (
              <div className="space-y-2">
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300">
                  Dataset Preview (First {previewRows.length} Rows • {selectedFile?.name})
                </h3>
                <div className="overflow-x-auto border border-slate-800 rounded-xl">
                  <table className="w-full text-left text-[11px]">
                    <thead className="bg-slate-900/90 text-slate-400 font-semibold border-b border-slate-800">
                      <tr>
                        {previewCols.map((col) => (
                          <th key={col} className="py-2 px-3 whitespace-nowrap">{col}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {previewRows.map((row, idx) => (
                        <tr key={idx} className="hover:bg-slate-800/40">
                          {previewCols.map((col) => (
                            <td key={col} className="py-1.5 px-3 whitespace-nowrap text-slate-200">
                              {row[col] === null || row[col] === undefined ? '—' : String(row[col])}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}
      </ChartCard>

      {/* 3. COLUMN MAPPING */}
      {uploadResult && (
        <ColumnMapperTable
          datasetId={uploadResult.dataset_id}
          uploadedColumns={uploadResult.inspection?.columns || []}
          mappingSuggestion={uploadResult.mapping_suggestion}
          onMappingConfirmed={handleMappingConfirmed}
        />
      )}

      {/* 4. CHURN CONFIGURATION */}
      {uploadResult && (
        <ChurnConfiguration
          datasetId={uploadResult.dataset_id}
          uploadedColumns={uploadResult.inspection?.columns || []}
          supportedRules={uploadResult.supported_churn_rules || []}
          targetDetection={targetDetection}
          onChurnConfigured={handleChurnConfigured}
        />
      )}

      {/* 5. FEATURE SELECTION */}
      {uploadResult && (
        <FeatureSelector
          datasetId={uploadResult.dataset_id}
          churnConfigured={churnConfigured}
          initialAnalysis={churnSummary?.feature_analysis || null}
          onFeaturesConfirmed={handleFeaturesConfirmed}
        />
      )}

      {/* 6. MODEL TRAINING */}
      {uploadResult && (
        <ChartCard
          title="6. Train Industry-Specific Model"
          subtitle="Trains Logistic Regression, Random Forest, and XGBoost on your validated dataset and selected features"
          badge={
            churnSummary?.label_source ? (
              <StatusBadge variant="info">
                Label Source: {churnSummary.label_source === 'rule_derived' ? 'Rule-Derived (Manager Confirmed)' : 'Observed Explicit Target'}
              </StatusBadge>
            ) : null
          }
          actions={
            <div className="flex items-center gap-2">
              <label className="text-xs font-semibold text-slate-400">Selection Metric:</label>
              <select
                value={selectionMetric}
                onChange={(e) => setSelectionMetric(e.target.value)}
                disabled={training}
                className="rs-input w-auto py-1.5"
              >
                <option value="roc_auc">ROC-AUC</option>
                <option value="f1_score">F1 Score</option>
                <option value="recall">Recall</option>
                <option value="precision">Precision</option>
                <option value="accuracy">Accuracy</option>
              </select>
            </div>
          }
        >
          {!canTrain && !trainResult && (
            <StateNotice
              type="info"
              message="Complete and confirm Column Mapping (with zero validation errors), Churn Configuration, and Feature Selection before training."
            />
          )}

          {canTrain && !trainResult && featureSummary && (
            <div className="p-3.5 rounded-xl rs-surface-muted text-xs text-slate-300 space-y-1 mb-4">
              <p className="font-semibold text-slate-100">Ready for Training — Configuration Summary</p>
              <p>
                <span className="text-slate-400">Selected Features:</span>{' '}
                <strong className="text-cyan-300">{featureSummary.total_selected}</strong>{' '}
                ({(featureSummary.selected_features || []).join(', ')})
              </p>
              <p>
                <span className="text-slate-400">Excluded Leakage/ID Columns:</span>{' '}
                {(featureSummary.excluded_columns || []).map((c) => c.name).join(', ') || 'None'}
              </p>
            </div>
          )}

          {trainError && <StateNotice type="error" title="Training Failed" message={trainError} />}

          {trainResult && (
            <div className="p-4 rounded-xl bg-emerald-500/10 border border-emerald-500/30 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-bold flex items-center gap-2 text-sm text-emerald-300">
                  <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                  <span>Training Complete — Selected: {trainResult.selected_model}</span>
                </span>
                <StatusBadge variant="success">
                  Label Source: {trainResult.label_source === 'rule_derived' ? 'Rule-Derived (Confirmed)' : 'Observed Explicit Target'}
                </StatusBadge>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
                <KpiCard label="Test Accuracy" value={`${trainResult.metrics?.accuracy}%`} accent="blue" />
                <KpiCard label="Test Precision" value={`${trainResult.metrics?.precision}%`} accent="blue" />
                <KpiCard label="Test Recall" value={`${trainResult.metrics?.recall}%`} accent="blue" />
                <KpiCard label="Test F1" value={`${trainResult.metrics?.f1_score}%`} accent="violet" />
                <KpiCard label="Test ROC-AUC" value={`${trainResult.metrics?.roc_auc}%`} accent="cyan" />
              </div>

              <div className="flex flex-wrap gap-2.5">
                <button type="button" onClick={() => onNavigate('dashboard')} className="rs-btn-secondary">
                  <span>Open Dashboard</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
                <button type="button" onClick={() => onNavigate('analysis')} className="rs-btn-secondary">
                  <span>View Model Analysis</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
                <button type="button" onClick={() => onNavigate('customers')} className="rs-btn-secondary">
                  <span>Browse Customers</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
                <button type="button" onClick={() => onNavigate('prediction')} className="rs-btn-primary">
                  <span>Predict Customer Risk</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          )}

          <div className="flex justify-end">
            <button type="button" onClick={handleTrain} disabled={!canTrain} className="rs-btn-primary">
              {training ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>Training Models (Wait for Completion)...</span>
                </>
              ) : (
                <>
                  <Cpu className="w-4 h-4" />
                  <span>Train Model</span>
                </>
              )}
            </button>
          </div>
        </ChartCard>
      )}
    </div>
  );
};

export default DatasetSetup;
