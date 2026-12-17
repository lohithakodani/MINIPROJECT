import React, { useEffect, useState } from 'react';
import axios from 'axios';
import { motion } from 'framer-motion';
import {
  BarChart,
  Bar,
  PieChart,
  Pie,
  Cell,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from 'recharts';
import {
  Activity,
  AlertTriangle,
  Cpu,
  Database,
  IndianRupee,
  Layers,
  ShieldAlert,
  TrendingUp,
  Users,
} from 'lucide-react';
import FeatureImportanceChart from '../charts/FeatureImportanceChart';
import {
  ChartCard,
  KpiCard,
  PageHeader,
  StateNotice,
  StatusBadge,
} from '../components/ui/DesignSystem';
import { formatReportingMoney, isInrReady } from '../utils/currency';

const CHURN_COLORS = ['#10b981', '#f43f5e'];
const RISK_COLORS = {
  Safe: '#10b981',
  Low: '#f59e0b',
  Medium: '#f97316',
  High: '#e11d48',
};

const DARK_TOOLTIP = {
  backgroundColor: '#0f172a',
  borderRadius: '12px',
  border: '1px solid #334155',
  color: '#f8fafc',
};

const SECTION_TABS = [
  { id: 'ALL', label: 'All Analytics' },
  { id: 'CHURN_BEHAVIOUR', label: 'Churn & Behaviour' },
  { id: 'MODEL', label: 'Model Performance' },
  { id: 'FINANCIAL_RETENTION', label: 'Financial & Retention' },
];

const Analytics = ({ activeDataset, onSelectDataset }) => {
  const [datasetsList, setDatasetsList] = useState([]);
  const [industryFilter, setIndustryFilter] = useState('ALL');
  const [sectionTab, setSectionTab] = useState('ALL');
  const [showChurnOverlay, setShowChurnOverlay] = useState(true);
  const [analytics, setAnalytics] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const selectedDatasetId =
    activeDataset?.mode === 'custom' && activeDataset?.datasetId
      ? activeDataset.datasetId
      : 'ibm_telco_default';

  useEffect(() => {
    const fetchDatasets = async () => {
      try {
        const res = await axios.get('/api/datasets');
        if (res.data?.status === 'success' && Array.isArray(res.data.datasets)) {
          setDatasetsList(res.data.datasets);
        }
      } catch {
        // Keep selector graceful if listing fails
      }
    };
    fetchDatasets();
  }, [activeDataset?.datasetId]);

  useEffect(() => {
    const fetchAnalytics = async () => {
      setLoading(true);
      setError(null);
      try {
        const url =
          activeDataset?.mode === 'custom' && activeDataset?.datasetId
            ? `/api/datasets/${activeDataset.datasetId}/analytics`
            : '/api/analytics';
        const res = await axios.get(url);
        if (res.data?.status !== 'success') {
          throw new Error(res.data?.message || 'Failed to load analytics.');
        }
        setAnalytics(res.data);
      } catch (err) {
        setAnalytics(null);
        setError(err?.response?.data?.message || err?.message || 'Unable to load analytics.');
      } finally {
        setLoading(false);
      }
    };
    fetchAnalytics();
  }, [activeDataset?.datasetId, activeDataset?.mode]);

  const handleDatasetChange = (e) => {
    const found = datasetsList.find((d) => d.dataset_id === e.target.value);
    if (found && onSelectDataset) {
      onSelectDataset(found);
    }
  };

  const filteredDatasets =
    industryFilter === 'ALL'
      ? datasetsList
      : datasetsList.filter((d) => d.industry === industryFilter);
  const uniqueIndustries = Array.from(new Set(datasetsList.map((d) => d.industry))).filter(Boolean);

  const curCtx = analytics?.currency_context || analytics?.currency || null;
  const inrReady = isInrReady(curCtx);
  const fmtMoney = (v, digits = 2) => formatReportingMoney(v, curCtx, digits);

  const churn = analytics?.churn_analytics || {};
  const behaviour = analytics?.behaviour_analytics || {};
  const modelInsights = analytics?.model_insights || {};
  const clv = analytics?.financial_analytics?.clv_analysis || {};
  const rar = analytics?.financial_analytics?.rar_analysis || {};
  const retention = analytics?.retention_analytics || {};
  const seg = retention?.segmentation || {};
  const recs = retention?.recommendations || {};
  const cmp = retention?.campaign_comparison || {};

  const recCategoryData = Object.entries(recs?.category_counts || {}).map(([name, count]) => ({
    name,
    count,
  }));

  const showChurnBehaviour = sectionTab === 'ALL' || sectionTab === 'CHURN_BEHAVIOUR';
  const showModel = sectionTab === 'ALL' || sectionTab === 'MODEL';
  const showFinRetention = sectionTab === 'ALL' || sectionTab === 'FINANCIAL_RETENTION';

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      className="space-y-6 pb-12 max-w-7xl mx-auto"
    >
      <PageHeader
        eyebrow="Business Intelligence"
        title="Advanced Analytics Dashboard"
        subtitle="Interactive churn, customer behaviour, model performance, INR financial exposure, and retention analytics derived from actual dataset records."
        badges={
          <>
            <StatusBadge variant="info">
              <Database className="w-3 h-3" />
              {activeDataset?.mode === 'custom'
                ? `${activeDataset.industryName} • ${activeDataset.datasetId}`
                : 'Telecommunications • ibm_telco_default'}
            </StatusBadge>
            <StatusBadge variant={inrReady ? 'success' : 'warning'}>
              <IndianRupee className="w-3 h-3" />
              {inrReady ? 'Reporting: INR (₹)' : 'INR Conversion Pending'}
            </StatusBadge>
          </>
        }
        actions={
          <div className="flex flex-wrap items-center gap-2.5 rs-surface p-2 rounded-2xl">
            <div className="flex items-center gap-1.5">
              <Layers className="w-3.5 h-3.5 text-cyan-400 ml-1" />
              <select
                value={industryFilter}
                onChange={(e) => setIndustryFilter(e.target.value)}
                aria-label="Filter by industry"
                className="rs-input w-auto py-1.5"
              >
                <option value="ALL">All Industries</option>
                {uniqueIndustries.map((ind) => (
                  <option key={ind} value={ind}>{ind}</option>
                ))}
              </select>
            </div>
            <select
              value={selectedDatasetId}
              onChange={handleDatasetChange}
              aria-label="Select trained dataset"
              className="rs-input w-auto max-w-xs py-1.5"
            >
              {filteredDatasets.length === 0 ? (
                <option value={selectedDatasetId}>
                  {activeDataset?.industryName || 'IBM Telco Customer Churn'}
                </option>
              ) : (
                filteredDatasets.map((d) => (
                  <option key={d.dataset_id} value={d.dataset_id}>{d.label}</option>
                ))
              )}
            </select>
          </div>
        }
      />

      {/* Interactive Section Focus Tabs */}
      <div className="flex flex-wrap items-center gap-2">
        {SECTION_TABS.map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setSectionTab(tab.id)}
            className={`px-3.5 py-2 rounded-xl text-xs font-semibold transition-all cursor-pointer ${
              sectionTab === tab.id
                ? 'bg-cyan-500/15 text-cyan-300 border border-cyan-500/40'
                : 'bg-slate-900/80 text-slate-400 border border-slate-800 hover:text-slate-200'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {loading && (
        <StateNotice
          type="loading"
          title="Loading Analytics"
          message={`Aggregating churn, behaviour, model, and financial insights for ${selectedDatasetId}...`}
        />
      )}

      {!loading && error && (
        <StateNotice type="error" title="Analytics Unavailable" message={error} />
      )}

      {!loading && !error && analytics && (
        <>
          {!inrReady && (
            <StateNotice
              type="warning"
              title="INR (₹) Reporting Conversion Pending"
              message={
                curCtx?.conversion_unavailable_reason ||
                'Configure and confirm the dataset currency and exchange rate on the Dashboard to display financial metrics in INR (₹).'
              }
            />
          )}

          {/* A. CHURN OVERVIEW */}
          {showChurnBehaviour && (
            <ChartCard
              title="A. Churn Overview"
              subtitle="Observed churn vs. retained split and model-predicted risk category distribution"
              badge={<StatusBadge variant="info">Industry: {analytics.industry}</StatusBadge>}
            >
              <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
                <KpiCard
                  label="Total Customers"
                  value={churn.total_customers != null ? churn.total_customers.toLocaleString() : 'N/A'}
                  subvalue={`Retained: ${churn.retained_count != null ? churn.retained_count.toLocaleString() : 'N/A'}`}
                  icon={Users}
                  accent="blue"
                />
                <KpiCard
                  label="Observed Churn Rate"
                  value={churn.churn_rate != null ? `${churn.churn_rate}%` : 'N/A'}
                  subvalue={`Churned: ${churn.churned_count != null ? churn.churned_count.toLocaleString() : 'N/A'}`}
                  icon={Activity}
                  accent="violet"
                />
                <KpiCard
                  label="High-Risk Customers"
                  value={churn.high_risk_count != null ? churn.high_risk_count.toLocaleString() : 'N/A'}
                  subvalue="Predicted probability > 75%"
                  icon={AlertTriangle}
                  accent="rose"
                />
                <KpiCard
                  label="Average Risk Score"
                  value={churn.average_risk != null ? `${churn.average_risk}%` : 'N/A'}
                  subvalue="Mean population risk"
                  icon={TrendingUp}
                  accent="cyan"
                />
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 pt-2">
                <div className="p-4 rounded-xl rs-surface-muted">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300 mb-3">
                    Observed Churn vs. Retained Distribution
                  </h3>
                  {churn.churn_split?.length > 0 ? (
                    <div className="h-64">
                      <ResponsiveContainer width="100%" height="100%">
                        <PieChart>
                          <Pie
                            data={churn.churn_split}
                            dataKey="value"
                            nameKey="name"
                            cx="50%"
                            cy="50%"
                            innerRadius={55}
                            outerRadius={85}
                            paddingAngle={3}
                          >
                            {churn.churn_split.map((_, idx) => (
                              <Cell key={idx} fill={CHURN_COLORS[idx % CHURN_COLORS.length]} stroke="#0f172a" strokeWidth={2} />
                            ))}
                          </Pie>
                          <Tooltip contentStyle={DARK_TOOLTIP} formatter={(val) => [Number(val).toLocaleString(), 'Customers']} />
                          <Legend wrapperStyle={{ fontSize: '12px', color: '#cbd5e1' }} />
                        </PieChart>
                      </ResponsiveContainer>
                    </div>
                  ) : (
                    <StateNotice type="empty" message="Observed churn split unavailable for this dataset." />
                  )}
                </div>

                <div className="p-4 rounded-xl rs-surface-muted">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300 mb-3">
                    Customer Risk Category Distribution
                  </h3>
                  {churn.risk_distribution?.length > 0 ? (
                    <div className="h-64">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={churn.risk_distribution}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                          <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#94a3b8' }} />
                          <YAxis tick={{ fontSize: 11, fill: '#94a3b8' }} />
                          <Tooltip contentStyle={DARK_TOOLTIP} formatter={(val) => [Number(val).toLocaleString(), 'Customers']} />
                          <Bar dataKey="count" name="Customers" radius={[8, 8, 0, 0]}>
                            {churn.risk_distribution.map((entry, idx) => (
                              <Cell key={idx} fill={RISK_COLORS[entry.name] || '#64748b'} />
                            ))}
                          </Bar>
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  ) : (
                    <StateNotice type="empty" message="Risk distribution unavailable." />
                  )}
                </div>
              </div>
            </ChartCard>
          )}

          {/* B. CUSTOMER BEHAVIOUR ANALYTICS */}
          {showChurnBehaviour && (
            <ChartCard
              title={`B. Customer Behaviour Analytics (${analytics.industry})`}
              subtitle="Industry-specific feature distributions and observed churn patterns across available attributes"
              actions={
                behaviour.available && (
                  <button
                    type="button"
                    onClick={() => setShowChurnOverlay((v) => !v)}
                    className="rs-btn-secondary py-1.5 px-3 text-[11px]"
                  >
                    {showChurnOverlay ? 'Overlay: Count + Churn Rate (%)' : 'Overlay: Customer Count Only'}
                  </button>
                )
              }
            >
              {behaviour.activity_metrics?.length > 0 && (
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  {behaviour.activity_metrics.map((m) => (
                    <div key={m.label} className="p-3.5 rounded-xl rs-surface-muted">
                      <p className="text-[10px] font-bold uppercase text-slate-400">{m.label}</p>
                      <p className="text-xl font-extrabold text-white font-['Outfit'] mt-0.5">{m.value}</p>
                    </div>
                  ))}
                </div>
              )}

              {!behaviour.available ? (
                <StateNotice
                  type="empty"
                  title="Behaviour Analytics Unavailable"
                  message={(behaviour.unavailable_notes || []).join(' ') || 'Required behaviour columns were not mapped.'}
                />
              ) : (
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                  {(behaviour.charts || []).map((chart) => {
                    const xKey = chart.type === 'bucket' ? 'bucket' : 'category';
                    const hasChurnRate = chart.data?.[0]?.churn_rate != null;
                    return (
                      <div key={chart.id} className="p-4 rounded-xl rs-surface-muted">
                        <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300 mb-3">
                          {chart.title}
                        </h3>
                        <div className="h-64">
                          <ResponsiveContainer width="100%" height="100%">
                            <BarChart data={chart.data}>
                              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                              <XAxis dataKey={xKey} tick={{ fontSize: 10, fill: '#94a3b8' }} />
                              <YAxis tick={{ fontSize: 11, fill: '#94a3b8' }} />
                              <Tooltip contentStyle={DARK_TOOLTIP} />
                              <Legend wrapperStyle={{ fontSize: '11px', color: '#cbd5e1' }} />
                              <Bar dataKey="count" name="Customers" fill="#06b6d4" radius={[6, 6, 0, 0]} />
                              {showChurnOverlay && hasChurnRate && (
                                <Bar dataKey="churn_rate" name="Churn Rate (%)" fill="#f43f5e" radius={[6, 6, 0, 0]} />
                              )}
                            </BarChart>
                          </ResponsiveContainer>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}

              {behaviour.unavailable_notes?.length > 0 && behaviour.available && (
                <StateNotice type="info" message={behaviour.unavailable_notes.join(' ')} />
              )}
            </ChartCard>
          )}

          {/* C. MODEL PERFORMANCE */}
          {showModel && (
            <ChartCard
              title="C. Model Performance & Global Feature Importance"
              subtitle="Validation model comparison used for selection vs. held-out final test metrics for the selected model"
              badge={
                <div className="flex flex-wrap items-center gap-2">
                  <StatusBadge variant="violet">
                    <Cpu className="w-3 h-3" />
                    Selected: {modelInsights.selected_model || 'N/A'}
                  </StatusBadge>
                  <StatusBadge variant="neutral">
                    Label: {modelInsights.label_source || 'explicit'}
                  </StatusBadge>
                </div>
              }
            >
              {modelInsights.final_test_metrics ? (
                <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
                  {[
                    ['Held-Out ROC-AUC', modelInsights.final_test_metrics.roc_auc],
                    ['Held-Out Accuracy', modelInsights.final_test_metrics.accuracy],
                    ['Held-Out Precision', modelInsights.final_test_metrics.precision],
                    ['Held-Out Recall', modelInsights.final_test_metrics.recall],
                    ['Held-Out F1-Score', modelInsights.final_test_metrics.f1],
                  ].map(([label, val]) => (
                    <div key={label} className="p-3 rounded-xl rs-surface-muted text-center">
                      <p className="text-[10px] font-bold uppercase text-slate-400">{label}</p>
                      <p className="text-lg font-extrabold text-white font-['Outfit'] mt-0.5">
                        {val != null ? `${val}%` : 'N/A'}
                      </p>
                    </div>
                  ))}
                </div>
              ) : (
                <StateNotice type="empty" message="Held-out final test metrics are unavailable for this model." />
              )}

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <div className="p-4 rounded-xl rs-surface-muted">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300 mb-3">
                    Global Feature Importance (SHAP Drivers)
                  </h3>
                  <FeatureImportanceChart dark={true} features={modelInsights.feature_importance} />
                </div>

                <div className="p-4 rounded-xl rs-surface-muted">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300 mb-3">
                    Validation Comparison ({modelInsights.selection_metric?.toUpperCase() || 'ROC_AUC'})
                  </h3>
                  {modelInsights.validation_comparison?.length > 0 ? (
                    <div className="h-72">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={modelInsights.validation_comparison}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                          <XAxis dataKey="model" tick={{ fontSize: 10, fill: '#94a3b8' }} />
                          <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: '#94a3b8' }} />
                          <Tooltip contentStyle={DARK_TOOLTIP} formatter={(v) => [`${v}%`]} />
                          <Legend wrapperStyle={{ fontSize: '11px', color: '#cbd5e1' }} />
                          <Bar dataKey="roc_auc" name="Validation ROC-AUC (%)" fill="#3b82f6" radius={[6, 6, 0, 0]} />
                          <Bar dataKey="f1" name="Validation F1 (%)" fill="#8b5cf6" radius={[6, 6, 0, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  ) : (
                    <StateNotice type="empty" message="Validation model comparison data is unavailable." />
                  )}
                </div>
              </div>
            </ChartCard>
          )}

          {/* D. FINANCIAL ANALYTICS */}
          {showFinRetention && (
            <ChartCard
              title="D. Financial Analytics (Observed vs. Scenario Estimates)"
              subtitle="Observed historical revenue is strictly separated from manager-confirmed forward CLV and Revenue at Risk estimates"
              badge={
                <StatusBadge variant={inrReady ? 'success' : 'warning'}>
                  <IndianRupee className="w-3 h-3" />
                  {inrReady ? 'INR (₹)' : 'INR Conversion Pending'}
                </StatusBadge>
              }
            >
              <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
                <KpiCard
                  label="Observed Historical Revenue"
                  value={clv.clv_available ? fmtMoney(clv.historical_summary?.total_historical_revenue, 0) : 'Unavailable'}
                  subvalue="Actual observed dataset total"
                  icon={IndianRupee}
                  accent="slate"
                />
                <KpiCard
                  label="Forward Scenario CLV (Total)"
                  value={clv.projected_clv_available ? fmtMoney(clv.forward_looking_summary?.total_forward_looking_clv, 0) : 'Pending Confirmation'}
                  subvalue="Manager-confirmed scenario estimate"
                  icon={TrendingUp}
                  accent="emerald"
                />
                <KpiCard
                  label="Monthly Revenue at Risk"
                  value={rar.revenue_at_risk_available ? fmtMoney(rar.summary?.total_monthly_revenue_at_risk) : 'Unavailable'}
                  subvalue="Expected monthly exposure"
                  icon={AlertTriangle}
                  accent="cyan"
                />
                <KpiCard
                  label="Avg Forward CLV / Customer"
                  value={clv.projected_clv_available ? fmtMoney(clv.forward_looking_summary?.average_forward_looking_clv) : 'Pending Confirmation'}
                  subvalue={
                    clv.clv_config
                      ? `Margin ${Math.round(clv.clv_config.margin * 100)}% • ${clv.clv_config.horizon_months}m horizon`
                      : 'Confirm CLV assumptions on Dashboard'
                  }
                  icon={IndianRupee}
                  accent="violet"
                />
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <div className="p-4 rounded-xl rs-surface-muted">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300 mb-3">
                    Customer Value Tier Distribution (Scenario Estimate)
                  </h3>
                  {clv.projected_clv_available && clv.value_distribution?.length > 0 ? (
                    <div className="h-64">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={clv.value_distribution}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                          <XAxis dataKey="tier" tick={{ fontSize: 10, fill: '#94a3b8' }} />
                          <YAxis tick={{ fontSize: 11, fill: '#94a3b8' }} />
                          <Tooltip contentStyle={DARK_TOOLTIP} formatter={(val) => [Number(val).toLocaleString(), 'Customers']} />
                          <Bar dataKey="count" name="Customers" fill="#10b981" radius={[6, 6, 0, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  ) : (
                    <StateNotice
                      type="empty"
                      message={clv.projected_clv_unavailable_reason || clv.clv_unavailable_reason || 'Forward value distribution pending manager confirmation.'}
                    />
                  )}
                </div>

                <div className="p-4 rounded-xl rs-surface-muted">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300 mb-3">
                    Risk-Tier Financial Exposure (Monthly RaR in INR)
                  </h3>
                  {rar.revenue_at_risk_available && rar.risk_tier_exposure?.length > 0 ? (
                    <div className="h-64">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={rar.risk_tier_exposure}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                          <XAxis dataKey="tier" tick={{ fontSize: 10, fill: '#94a3b8' }} />
                          <YAxis tick={{ fontSize: 11, fill: '#94a3b8' }} />
                          <Tooltip contentStyle={DARK_TOOLTIP} formatter={(val) => [fmtMoney(val), 'Monthly RaR']} />
                          <Bar dataKey="monthly_revenue_at_risk" name="Monthly RaR" fill="#06b6d4" radius={[6, 6, 0, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  ) : (
                    <StateNotice
                      type="empty"
                      message={rar.revenue_at_risk_unavailable_reason || 'Financial exposure unavailable for this dataset.'}
                    />
                  )}
                </div>
              </div>
            </ChartCard>
          )}

          {/* E. RETENTION ANALYTICS */}
          {showFinRetention && (
            <ChartCard
              title="E. Retention Analytics & Campaign Scenario Comparisons"
              subtitle="Customer segments, priority queue distribution, recommendation categories, and saved campaign scenarios (scenario estimates only)"
              badge={<StatusBadge variant="violet"><ShieldAlert className="w-3 h-3" />Decision Support</StatusBadge>}
            >
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                <div className="p-4 rounded-xl rs-surface-muted">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300 mb-3">
                    Customer Segments
                  </h3>
                  {seg.segmentation_available && seg.segment_counts?.length > 0 ? (
                    <div className="h-60">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={seg.segment_counts} layout="vertical">
                          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                          <XAxis type="number" tick={{ fontSize: 10, fill: '#94a3b8' }} />
                          <YAxis dataKey="segment" type="category" width={120} tick={{ fontSize: 9, fill: '#cbd5e1' }} />
                          <Tooltip contentStyle={DARK_TOOLTIP} formatter={(val) => [Number(val).toLocaleString(), 'Customers']} />
                          <Bar dataKey="count" fill="#3b82f6" radius={[0, 6, 6, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  ) : (
                    <StateNotice type="empty" message="Segmentation unavailable." />
                  )}
                </div>

                <div className="p-4 rounded-xl rs-surface-muted">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300 mb-3">
                    Priority Queue Summary (Top 50)
                  </h3>
                  {retention.priority_distribution?.some((d) => d.count > 0) ? (
                    <div className="h-60">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={retention.priority_distribution}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                          <XAxis dataKey="tier" tick={{ fontSize: 9, fill: '#94a3b8' }} />
                          <YAxis tick={{ fontSize: 10, fill: '#94a3b8' }} />
                          <Tooltip contentStyle={DARK_TOOLTIP} />
                          <Bar dataKey="count" fill="#06b6d4" radius={[6, 6, 0, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  ) : (
                    <StateNotice type="empty" message="Priority queue unavailable." />
                  )}
                </div>

                <div className="p-4 rounded-xl rs-surface-muted">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300 mb-3">
                    Recommendation Categories
                  </h3>
                  {recCategoryData.length > 0 ? (
                    <div className="h-60">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={recCategoryData}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                          <XAxis dataKey="name" tick={{ fontSize: 9, fill: '#94a3b8' }} />
                          <YAxis tick={{ fontSize: 10, fill: '#94a3b8' }} />
                          <Tooltip contentStyle={DARK_TOOLTIP} />
                          <Bar dataKey="count" fill="#8b5cf6" radius={[6, 6, 0, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  ) : (
                    <StateNotice type="empty" message="No recommendation categories generated." />
                  )}
                </div>
              </div>

              {cmp.scenarios?.length > 0 ? (
                <div className="space-y-2">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300">
                    Saved Campaign Scenario Comparisons (Scenario Estimates Only)
                  </h3>
                  <div className="overflow-x-auto rounded-xl border border-slate-800">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="bg-slate-900/90 border-b border-slate-800 text-slate-400 font-semibold uppercase text-[10px]">
                          <th className="py-2.5 px-3">Scenario</th>
                          <th className="py-2.5 px-3">Segment</th>
                          <th className="py-2.5 px-3">Targeted</th>
                          <th className="py-2.5 px-3">Total Cost</th>
                          <th className="py-2.5 px-3">Net Benefit (Est.)</th>
                          <th className="py-2.5 px-3">ROI</th>
                          <th className="py-2.5 px-3">Break-Even</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/70">
                        {cmp.scenarios.map((sc) => (
                          <tr key={sc.scenario_id} className="hover:bg-slate-800/40">
                            <td className="py-2.5 px-3 font-semibold text-slate-200">{sc.campaign_name}</td>
                            <td className="py-2.5 px-3 text-slate-400">{sc.target_segment}</td>
                            <td className="py-2.5 px-3 text-slate-300">{sc.targeted_customers?.toLocaleString()}</td>
                            <td className="py-2.5 px-3 text-slate-300">{formatReportingMoney(sc.total_campaign_cost, sc.currency)}</td>
                            <td className="py-2.5 px-3 font-bold text-white">{formatReportingMoney(sc.net_expected_benefit, sc.currency)}</td>
                            <td className="py-2.5 px-3 font-semibold text-cyan-300">{sc.roi_pct != null ? `${sc.roi_pct}%` : 'N/A'}</td>
                            <td className="py-2.5 px-3 text-slate-300">
                              {sc.break_even_success_rate_pct != null ? `${sc.break_even_success_rate_pct}%` : 'N/A'}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              ) : (
                <StateNotice
                  type="empty"
                  message="No saved campaign scenarios yet. Create scenarios in Dashboard Campaign Cost-Benefit Analysis to compare them here."
                />
              )}
            </ChartCard>
          )}
        </>
      )}
    </motion.div>
  );
};

export default Analytics;
