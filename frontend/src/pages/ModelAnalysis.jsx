import React from 'react';
import { motion } from 'framer-motion';
import {
  Award,
  BarChart2,
  Cpu,
  Database,
  Layers,
  ShieldCheck,
  Sparkles,
  Star,
  Users,
  Zap,
} from 'lucide-react';
import ModelComparisonChart from '../charts/ModelComparisonChart';
import FeatureImportanceChart from '../charts/FeatureImportanceChart';
import ROCCurveChart from '../charts/ROCCurveChart';
import {
  ChartCard,
  KpiCard,
  PageHeader,
  StateNotice,
  StatusBadge,
} from '../components/ui/DesignSystem';

const ModelAnalysis = ({ modelAnalysisData, activeDataset, onNavigate }) => {
  const isAvailable = Boolean(modelAnalysisData && (modelAnalysisData.selected_model || modelAnalysisData.best_model_name));
  const bestModelName = modelAnalysisData?.selected_model || modelAnalysisData?.best_model_name || 'Not trained yet';

  const accuracy = modelAnalysisData?.accuracy ?? null;
  const precision = modelAnalysisData?.precision ?? null;
  const recall = modelAnalysisData?.recall ?? null;
  const f1Score = modelAnalysisData?.f1_score ?? null;
  const rocAuc = modelAnalysisData?.roc_auc ?? null;
  const prAuc = modelAnalysisData?.pr_auc ?? null;

  const trainingSamples = modelAnalysisData?.training_samples ?? null;
  const validationSamples = modelAnalysisData?.validation_samples ?? null;
  const testingSamples = modelAnalysisData?.testing_samples ?? null;
  const numberOfFeatures = modelAnalysisData?.number_of_features ?? null;
  const smoteApplied = modelAnalysisData?.smote_applied;
  const selectionStage = modelAnalysisData?.selection_stage || 'validation';
  const selectionMetric = modelAnalysisData?.selection_metric || 'roc_auc';
  const evaluationWarning = modelAnalysisData?.evaluation_warning || null;
  const xgbTuning = modelAnalysisData?.xgboost_tuning || null;
  const trainingTime = modelAnalysisData?.training_time ?? null;
  const inferenceTime = modelAnalysisData?.inference_time ?? null;

  const cm = modelAnalysisData?.confusion_matrix ?? null;
  const [tn, fp] = cm?.[0] ?? [null, null];
  const [fn, tp] = cm?.[1] ?? [null, null];
  const comparisonList = modelAnalysisData?.comparison || [];
  const rocPoints = modelAnalysisData?.roc_curve || [];
  const shapFeatures = modelAnalysisData?.shap_features || [];

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      className="space-y-6 pb-12 max-w-7xl mx-auto"
    >
      <PageHeader
        eyebrow="Machine Learning Evaluation"
        title="Model Evaluation & Analysis"
        subtitle="Validation model selection benchmark, held-out final test metrics, confusion matrix, ROC curve, and global SHAP drivers."
        badges={
          <>
            <StatusBadge variant="info">
              <Database className="w-3 h-3" />
              {activeDataset?.mode === 'custom'
                ? `${activeDataset.industryName} • ${activeDataset.datasetId}`
                : 'Telecommunications • ibm_telco_default'}
            </StatusBadge>
            <StatusBadge variant={isAvailable ? 'violet' : 'warning'}>
              <Cpu className="w-3 h-3" />
              {isAvailable ? `Selected: ${bestModelName}` : 'Model Not Trained'}
            </StatusBadge>
            {modelAnalysisData?.label_source && (
              <StatusBadge variant="neutral">
                Label Source: {modelAnalysisData.label_source}
              </StatusBadge>
            )}
          </>
        }
        actions={
          onNavigate && (
            <>
              <button type="button" onClick={() => onNavigate('customers')} className="rs-btn-secondary">
                <Users className="w-3.5 h-3.5 text-cyan-400" />
                <span>Individual SHAP (Customers)</span>
              </button>
              <button type="button" onClick={() => onNavigate('prediction')} className="rs-btn-primary">
                <Sparkles className="w-3.5 h-3.5" />
                <span>What-If Prediction</span>
              </button>
            </>
          )
        }
      />

      {!isAvailable ? (
        <StateNotice
          type="warning"
          title="Model Evaluation Unavailable"
          message="No trained model artifact is available for the selected dataset yet. Train a model in Datasets before inspecting evaluation metrics."
        />
      ) : (
        <>
          {/* Held-Out Final Test KPIs */}
          <ChartCard
            title={`Selected Model: ${bestModelName}`}
            subtitle={`Selected on ${selectionStage} (${selectionMetric.toUpperCase()}) • Evaluated once on untouched 20% held-out test split`}
            badge={
              <div className="flex flex-wrap items-center gap-2">
                <StatusBadge variant="success">
                  <Award className="w-3 h-3" />
                  {smoteApplied === false ? 'No SMOTE' : 'SMOTE (Train Only)'}
                </StatusBadge>
              </div>
            }
          >
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
              <KpiCard label="Test Accuracy" value={accuracy != null ? `${accuracy}%` : 'N/A'} accent="blue" />
              <KpiCard label="Test Precision" value={precision != null ? `${precision}%` : 'N/A'} accent="blue" />
              <KpiCard label="Test Recall" value={recall != null ? `${recall}%` : 'N/A'} accent="blue" />
              <KpiCard label="Test F1-Score" value={f1Score != null ? `${f1Score}%` : 'N/A'} accent="violet" />
              <KpiCard label="Test ROC-AUC" value={rocAuc != null ? `${rocAuc}%` : 'N/A'} accent="cyan" />
              <KpiCard label="Test PR-AUC" value={prAuc != null ? `${prAuc}%` : 'N/A'} accent="emerald" />
            </div>

            {modelAnalysisData?.excluded_leakage_columns?.length > 0 && (
              <StateNotice
                type="info"
                title="Target & Leakage Protection"
                message={`Excluded columns: ${modelAnalysisData.excluded_leakage_columns.join(', ')}`}
              />
            )}
            {evaluationWarning && <StateNotice type="warning" title="Evaluation Notice" message={evaluationWarning} />}
            {xgbTuning?.enabled && xgbTuning?.best_params && (
              <StateNotice
                type="info"
                title={`XGBoost Validation Tuning (${xgbTuning.candidates_evaluated} candidates, ${xgbTuning.selection_metric})`}
                message={Object.entries(xgbTuning.best_params).map(([k, v]) => `${k}=${v}`).join(', ')}
              />
            )}
          </ChartCard>

          {/* Training & Split Metadata */}
          <ChartCard
            title="Training & Evaluation Metadata"
            subtitle="Partition sizes, feature dimensionality, and execution timing"
            badge={<Zap className="w-4 h-4 text-cyan-400" />}
          >
            <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3 text-center">
              {[
                ['Training (60%)', trainingSamples != null ? trainingSamples.toLocaleString() : 'N/A'],
                ['Validation (20%)', validationSamples != null ? validationSamples.toLocaleString() : 'N/A'],
                ['Final Test (20%)', testingSamples != null ? testingSamples.toLocaleString() : 'N/A'],
                ['Features', numberOfFeatures ?? 'N/A'],
                ['SMOTE', smoteApplied === false ? 'Not Needed' : 'Train Only'],
                ['Train Time', trainingTime != null ? `${trainingTime}s` : 'N/A'],
                ['Inference', inferenceTime != null ? `${inferenceTime}ms` : 'N/A'],
              ].map(([label, val]) => (
                <div key={label} className="p-3 rounded-xl rs-surface-muted">
                  <span className="text-[10px] font-bold uppercase text-slate-400">{label}</span>
                  <p className="text-sm font-extrabold text-white font-['Outfit'] mt-1">{val}</p>
                </div>
              ))}
            </div>
          </ChartCard>

          {/* Validation Comparison (Selection Stage) */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            <ChartCard
              className="lg:col-span-6"
              title="Validation Set Model Comparison"
              subtitle="Selection stage metrics (final test metrics are never used to pick the winning model)"
              badge={<Layers className="w-4 h-4 text-cyan-400" />}
            >
              {comparisonList.length === 0 ? (
                <StateNotice type="empty" message="Validation model comparison data is unavailable." />
              ) : (
                <div className="overflow-x-auto rounded-xl border border-slate-800">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="bg-slate-900/90 border-b border-slate-800 text-slate-400 font-semibold uppercase text-[10px]">
                        <th className="py-2.5 px-3">Algorithm</th>
                        <th className="py-2.5 px-3">ROC-AUC</th>
                        <th className="py-2.5 px-3">PR-AUC</th>
                        <th className="py-2.5 px-3">Acc</th>
                        <th className="py-2.5 px-3">Prec</th>
                        <th className="py-2.5 px-3">Rec</th>
                        <th className="py-2.5 px-3">F1</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {comparisonList.map((row, idx) => {
                        const isBest = row.model === bestModelName;
                        return (
                          <tr key={idx} className={isBest ? 'bg-cyan-500/10 font-bold' : 'hover:bg-slate-800/40'}>
                            <td className="py-3 px-3 text-white flex items-center gap-1.5 whitespace-nowrap">
                              <span>{row.model}</span>
                              {isBest && (
                                <StatusBadge variant="info">
                                  <Star className="w-2.5 h-2.5" />
                                  Selected
                                </StatusBadge>
                              )}
                            </td>
                            <td className="py-3 px-3 text-cyan-300">{row.roc_auc}%</td>
                            <td className="py-3 px-3 text-slate-300">{row.pr_auc != null ? `${row.pr_auc}%` : 'N/A'}</td>
                            <td className="py-3 px-3 text-slate-300">{row.accuracy}%</td>
                            <td className="py-3 px-3 text-slate-300">{row.precision}%</td>
                            <td className="py-3 px-3 text-slate-300">{row.recall}%</td>
                            <td className="py-3 px-3 text-white">{row.f1_score}%</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </ChartCard>

            <ChartCard
              className="lg:col-span-6"
              title="Validation Metrics Visualization"
              subtitle="Accuracy, F1-Score, and ROC-AUC across competing algorithms"
              badge={<BarChart2 className="w-4 h-4 text-cyan-400" />}
            >
              <ModelComparisonChart dark={true} data={comparisonList} />
            </ChartCard>
          </div>

          {/* ROC Curve & Confusion Matrix */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            <ChartCard
              className="lg:col-span-7"
              title="ROC Curve (Held-Out Final Test)"
              subtitle={`ROC-AUC = ${rocAuc != null ? (rocAuc > 1 ? (rocAuc / 100).toFixed(3) : rocAuc) : 'N/A'}`}
            >
              {rocPoints.length > 0 ? (
                <ROCCurveChart dark={true} rocPoints={rocPoints} auc={rocAuc} modelName={bestModelName} />
              ) : (
                <StateNotice type="empty" message="ROC curve coordinates are unavailable for this model artifact." />
              )}
            </ChartCard>

            <ChartCard
              className="lg:col-span-5"
              title="Confusion Matrix (Held-Out Final Test)"
              subtitle="20% stratified holdout evaluation counts"
              badge={<ShieldCheck className="w-4 h-4 text-emerald-400" />}
            >
              {cm ? (
                <div className="grid grid-cols-2 gap-3 text-center">
                  <div className="p-4 rounded-xl bg-emerald-500/10 border border-emerald-500/30">
                    <span className="text-[10px] font-bold text-emerald-300 uppercase">True Negative (TN)</span>
                    <p className="text-2xl font-extrabold text-white font-['Outfit'] mt-1">{tn ?? 'N/A'}</p>
                    <span className="text-[11px] text-emerald-300/80">Correct Retained</span>
                  </div>
                  <div className="p-4 rounded-xl bg-amber-500/10 border border-amber-500/30">
                    <span className="text-[10px] font-bold text-amber-300 uppercase">False Positive (FP)</span>
                    <p className="text-2xl font-extrabold text-white font-['Outfit'] mt-1">{fp ?? 'N/A'}</p>
                    <span className="text-[11px] text-amber-300/80">False Alarm</span>
                  </div>
                  <div className="p-4 rounded-xl bg-rose-500/10 border border-rose-500/30">
                    <span className="text-[10px] font-bold text-rose-300 uppercase">False Negative (FN)</span>
                    <p className="text-2xl font-extrabold text-white font-['Outfit'] mt-1">{fn ?? 'N/A'}</p>
                    <span className="text-[11px] text-rose-300/80">Missed Churn</span>
                  </div>
                  <div className="p-4 rounded-xl bg-cyan-500/10 border border-cyan-500/30">
                    <span className="text-[10px] font-bold text-cyan-300 uppercase">True Positive (TP)</span>
                    <p className="text-2xl font-extrabold text-white font-['Outfit'] mt-1">{tp ?? 'N/A'}</p>
                    <span className="text-[11px] text-cyan-300/80">Correct Churn</span>
                  </div>
                </div>
              ) : (
                <StateNotice type="empty" message="Confusion matrix data is unavailable for this model artifact." />
              )}
            </ChartCard>
          </div>

          {/* Global Feature Importance */}
          <ChartCard
            title="Global Feature Importance (SHAP Drivers)"
            subtitle="Top global model drivers; open Customers for per-customer SHAP explanations"
          >
            <FeatureImportanceChart dark={true} features={shapFeatures} />
          </ChartCard>
        </>
      )}
    </motion.div>
  );
};

export default ModelAnalysis;
