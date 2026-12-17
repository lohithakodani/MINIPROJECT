import React, { useEffect, useState } from 'react';
import axios from 'axios';
import { motion } from 'framer-motion';
import {
  ArrowLeft,
  ArrowUpDown,
  ChevronLeft,
  ChevronRight,
  Cpu,
  Database,
  IndianRupee,
  Search,
  ShieldAlert,
  Sparkles,
  TrendingDown,
  TrendingUp,
  UserCheck,
  Users,
} from 'lucide-react';
import {
  ChartCard,
  KpiCard,
  PageHeader,
  StateNotice,
  StatusBadge,
} from '../components/ui/DesignSystem';
import { formatReportingMoney } from '../utils/currency';

const riskBadgeVariant = (cat) => {
  if (cat === 'High') return 'danger';
  if (cat === 'Medium') return 'warning';
  if (cat === 'Low') return 'info';
  if (cat === 'Safe') return 'success';
  return 'neutral';
};

const Customers = ({ activeDataset, onNavigate }) => {
  const [search, setSearch] = useState('');
  const [debouncedSearch, setDebouncedSearch] = useState('');
  const [riskFilter, setRiskFilter] = useState('ALL');
  const [segmentFilter, setSegmentFilter] = useState('ALL');
  const [sortBy, setSortBy] = useState('churn_probability');
  const [sortDir, setSortDir] = useState('desc');
  const [page, setPage] = useState(1);

  const [listData, setListData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const [selectedCustomerId, setSelectedCustomerId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState(null);

  useEffect(() => {
    const t = setTimeout(() => {
      setDebouncedSearch(search);
      setPage(1);
    }, 250);
    return () => clearTimeout(t);
  }, [search]);

  useEffect(() => {
    setSelectedCustomerId(null);
    setDetail(null);
    setPage(1);
  }, [activeDataset?.datasetId, activeDataset?.mode]);

  useEffect(() => {
    const fetchCustomers = async () => {
      setLoading(true);
      setError(null);
      try {
        const base =
          activeDataset?.mode === 'custom' && activeDataset?.datasetId
            ? `/api/datasets/${activeDataset.datasetId}/customers`
            : '/api/customers';
        const res = await axios.get(base, {
          params: {
            search: debouncedSearch,
            risk: riskFilter,
            segment: segmentFilter,
            sort_by: sortBy,
            sort_dir: sortDir,
            page,
            page_size: 20,
          },
        });
        if (res.data?.status !== 'success') {
          throw new Error(res.data?.message || 'Failed to load customers.');
        }
        setListData(res.data);
      } catch (err) {
        setListData(null);
        setError(err?.response?.data?.message || err?.message || 'Unable to load customer records.');
      } finally {
        setLoading(false);
      }
    };
    fetchCustomers();
  }, [activeDataset?.datasetId, activeDataset?.mode, debouncedSearch, riskFilter, segmentFilter, sortBy, sortDir, page]);

  const openCustomerDetail = async (customerId) => {
    setSelectedCustomerId(customerId);
    setDetail(null);
    setDetailError(null);
    setDetailLoading(true);
    try {
      const base =
        activeDataset?.mode === 'custom' && activeDataset?.datasetId
          ? `/api/datasets/${activeDataset.datasetId}/customers/${encodeURIComponent(customerId)}`
          : `/api/customers/${encodeURIComponent(customerId)}`;
      const res = await axios.get(base);
      if (res.data?.status !== 'success') {
        throw new Error(res.data?.message || 'Failed to load customer detail.');
      }
      setDetail(res.data.customer);
    } catch (err) {
      setDetailError(err?.response?.data?.message || err?.message || 'Unable to load customer detail.');
    } finally {
      setDetailLoading(false);
    }
  };

  const curCtx = listData?.currency_context || listData?.currency || null;
  const inrReady = Boolean(listData?.inr_ready);
  const fmtMoney = (v, digits = 2) => formatReportingMoney(v, curCtx, digits);

  // DETAIL VIEW
  if (selectedCustomerId) {
    const dCurCtx = detail?.financial_context?.currency_context || detail?.financial_context?.currency || curCtx;
    const fmtDetailMoney = (v, digits = 2) => formatReportingMoney(v, dCurCtx, digits);

    return (
      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        exit={{ opacity: 0 }}
        className="space-y-6 pb-12 max-w-7xl mx-auto"
      >
        <PageHeader
          eyebrow="Customer Decision Workflow"
          title={`Customer Profile: ${selectedCustomerId}`}
          subtitle="Observed attributes, model churn probability, individual SHAP explanation, INR financial context, and retention actions."
          badges={
            <>
              <StatusBadge variant="info">
                <Database className="w-3 h-3" />
                {activeDataset?.mode === 'custom'
                  ? `${activeDataset.industryName} • ${activeDataset.datasetId}`
                  : 'Telecommunications • ibm_telco_default'}
              </StatusBadge>
              {detail?.prediction && (
                <StatusBadge variant={riskBadgeVariant(detail.prediction.risk_category)}>
                  {detail.prediction.risk_category} Risk ({detail.prediction.churn_probability}%)
                </StatusBadge>
              )}
            </>
          }
          actions={
            <>
              <button
                type="button"
                onClick={() => {
                  setSelectedCustomerId(null);
                  setDetail(null);
                }}
                className="rs-btn-secondary"
              >
                <ArrowLeft className="w-3.5 h-3.5" />
                <span>Back to Customers</span>
              </button>
              {onNavigate && (
                <button type="button" onClick={() => onNavigate('prediction')} className="rs-btn-primary">
                  <Sparkles className="w-3.5 h-3.5" />
                  <span>What-If Prediction</span>
                </button>
              )}
            </>
          }
        />

        {detailLoading && (
          <StateNotice
            type="loading"
            title="Loading Customer Detail"
            message={`Computing individual SHAP attributions and financial context for ${selectedCustomerId}...`}
          />
        )}

        {!detailLoading && detailError && <StateNotice type="error" title="Detail Unavailable" message={detailError} />}

        {!detailLoading && !detailError && detail && (
          <>
            {/* KPI Summary Row */}
            <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
              <KpiCard
                label="Predicted Churn Probability"
                value={`${detail.prediction.churn_probability}%`}
                subvalue={`Model: ${detail.prediction.selected_model || 'Trained Model'} • ${detail.prediction.predicted_label}`}
                icon={Cpu}
                accent="rose"
              />
              <KpiCard
                label="Observed Churn Outcome"
                value={detail.actual_churn ?? 'Unavailable'}
                subvalue="Actual recorded label (separate from model prediction)"
                icon={UserCheck}
                accent="blue"
              />
              <KpiCard
                label="Customer Segment"
                value={detail.segment?.name || 'Unclassified'}
                subvalue={detail.segment?.value_basis || 'Value × Risk segmentation'}
                icon={Users}
                accent="violet"
              />
              <KpiCard
                label="Monthly Revenue at Risk"
                value={
                  detail.financial_context?.rar_available
                    ? fmtDetailMoney(detail.financial_context.monthly_revenue_at_risk)
                    : 'Unavailable'
                }
                subvalue={
                  detail.financial_context?.projected_clv_available
                    ? `Forward CLV: ${fmtDetailMoney(detail.financial_context.forward_looking_clv, 0)}`
                    : 'Forward CLV pending manager confirmation'
                }
                icon={IndianRupee}
                accent="cyan"
              />
            </div>

            {/* Individual SHAP Explanation */}
            <ChartCard
              title="Individual Churn Explanation (SHAP Attribution)"
              subtitle="Per-customer feature contributions pushing predicted risk up or down (statistical attribution, not causal proof)"
            >
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="p-4 rounded-xl rs-surface-muted space-y-2.5">
                  <div className="flex items-center gap-2 text-xs font-bold text-rose-300 uppercase">
                    <TrendingUp className="w-4 h-4" />
                    <span>Risk-Increasing Drivers</span>
                  </div>
                  {detail.shap?.shap_contributions?.positive?.length > 0 ? (
                    detail.shap.shap_contributions.positive.map((item) => (
                      <div key={item.raw_feature} className="flex items-center justify-between text-xs py-1.5 border-b border-slate-800/70 last:border-none">
                        <span className="text-slate-200 font-medium">{item.feature}</span>
                        <span className="font-bold text-rose-300">+{item.shap_value}</span>
                      </div>
                    ))
                  ) : (
                    <p className="text-xs text-slate-400">No positive risk drivers reported.</p>
                  )}
                </div>

                <div className="p-4 rounded-xl rs-surface-muted space-y-2.5">
                  <div className="flex items-center gap-2 text-xs font-bold text-emerald-300 uppercase">
                    <TrendingDown className="w-4 h-4" />
                    <span>Protective / Risk-Reducing Drivers</span>
                  </div>
                  {detail.shap?.shap_contributions?.negative?.length > 0 ? (
                    detail.shap.shap_contributions.negative.map((item) => (
                      <div key={item.raw_feature} className="flex items-center justify-between text-xs py-1.5 border-b border-slate-800/70 last:border-none">
                        <span className="text-slate-200 font-medium">{item.feature}</span>
                        <span className="font-bold text-emerald-300">{item.shap_value}</span>
                      </div>
                    ))
                  ) : (
                    <p className="text-xs text-slate-400">No negative protective drivers reported.</p>
                  )}
                </div>
              </div>
              {detail.shap?.explanation && (
                <StateNotice type="info" message={detail.shap.explanation} />
              )}
            </ChartCard>

            {/* Financial Context + Observed Attributes */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
              <ChartCard
                className="lg:col-span-5"
                title="Financial Context (INR)"
                subtitle="Observed revenue vs. forward-looking estimates"
              >
                <div className="space-y-3 text-xs">
                  <div className="p-3 rounded-xl rs-surface-muted flex items-center justify-between">
                    <span className="text-slate-400 font-medium">Observed Historical Revenue</span>
                    <span className="font-bold text-white">
                      {detail.financial_context?.historical_revenue != null
                        ? fmtDetailMoney(detail.financial_context.historical_revenue)
                        : 'Unavailable'}
                    </span>
                  </div>
                  <div className="p-3 rounded-xl rs-surface-muted flex items-center justify-between">
                    <span className="text-slate-400 font-medium">Forward Scenario CLV</span>
                    <span className="font-bold text-emerald-300">
                      {detail.financial_context?.projected_clv_available
                        ? fmtDetailMoney(detail.financial_context.forward_looking_clv)
                        : 'Pending Confirmation'}
                    </span>
                  </div>
                  <div className="p-3 rounded-xl rs-surface-muted flex items-center justify-between">
                    <span className="text-slate-400 font-medium">Monthly Revenue at Risk</span>
                    <span className="font-bold text-cyan-300">
                      {detail.financial_context?.rar_available
                        ? fmtDetailMoney(detail.financial_context.monthly_revenue_at_risk)
                        : 'Unavailable'}
                    </span>
                  </div>
                  {detail.financial_context?.unavailable_reason && (
                    <StateNotice type="warning" message={detail.financial_context.unavailable_reason} />
                  )}
                  {onNavigate && (
                    <button
                      type="button"
                      onClick={() => onNavigate('dashboard')}
                      className="rs-btn-secondary w-full"
                    >
                      Open Campaign Cost-Benefit Analysis
                    </button>
                  )}
                </div>
              </ChartCard>

              <ChartCard
                className="lg:col-span-7"
                title="Customer Attributes (Observed)"
                subtitle="Dataset attributes excluding post-churn leakage fields"
              >
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 text-xs">
                  {Object.entries(detail.observed_attributes || {}).map(([k, v]) => (
                    <div key={k} className="p-2.5 rounded-xl rs-surface-muted">
                      <p className="text-[10px] font-bold uppercase text-slate-400 truncate">{k}</p>
                      <p className="text-slate-100 font-semibold mt-0.5 truncate">{String(v)}</p>
                    </div>
                  ))}
                </div>
              </ChartCard>
            </div>

            {/* Retention Recommendations */}
            <ChartCard
              title="Retention Recommendations"
              subtitle="Decision-support actions tailored to this customer's profile and risk drivers"
              badge={
                <StatusBadge variant="violet">
                  <ShieldAlert className="w-3 h-3" />
                  {detail.recommendations?.length || 0} Actions
                </StatusBadge>
              }
            >
              {detail.recommendations?.length > 0 ? (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {detail.recommendations.map((rec, idx) => (
                    <div key={idx} className="p-3.5 rounded-xl rs-surface-muted space-y-1.5 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-bold text-white">{rec.suggested_action}</span>
                        <StatusBadge
                          variant={
                            rec.priority_level === 'Critical'
                              ? 'danger'
                              : rec.priority_level === 'High'
                              ? 'warning'
                              : 'info'
                          }
                        >
                          {rec.priority_level}
                        </StatusBadge>
                      </div>
                      <p className="text-slate-300">{rec.reason}</p>
                      <p className="text-[11px] text-slate-400">
                        Category: {rec.category} • Evidence: {rec.confidence_level}
                      </p>
                    </div>
                  ))}
                </div>
              ) : (
                <StateNotice type="empty" message="No specific retention interventions triggered for this customer." />
              )}
              <StateNotice type="info" message={detail.disclaimer} />
            </ChartCard>
          </>
        )}
      </motion.div>
    );
  }

  // CUSTOMER LIST VIEW
  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      className="space-y-6 pb-12 max-w-7xl mx-auto"
    >
      <PageHeader
        eyebrow="Customer Intelligence"
        title="Customer Management"
        subtitle="Search, filter, and inspect individual customer churn risk, SHAP explanations, INR financial exposure, and retention recommendations."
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
          onNavigate && (
            <button type="button" onClick={() => onNavigate('prediction')} className="rs-btn-primary">
              <Sparkles className="w-3.5 h-3.5" />
              <span>Run What-If Prediction</span>
            </button>
          )
        }
      />

      {listData && (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <KpiCard
            label="Total Dataset Customers"
            value={listData.total_customers?.toLocaleString()}
            subvalue={`Industry: ${listData.industry}`}
            icon={Users}
            accent="blue"
          />
          <KpiCard
            label="Matching Filter Results"
            value={listData.filtered_count?.toLocaleString()}
            subvalue={`Showing page ${listData.page} of ${listData.total_pages}`}
            icon={Search}
            accent="cyan"
          />
          <KpiCard
            label="Financial Value Basis"
            value={inrReady ? 'INR (₹)' : 'INR Pending'}
            subvalue={listData.value_basis || 'Configure CLV / currency on Dashboard'}
            icon={IndianRupee}
            accent="violet"
          />
        </div>
      )}

      <ChartCard
        title="Customer Directory"
        subtitle="Click any customer row to inspect individual SHAP explanations, financial context, and retention recommendations"
      >
        {/* Search, Filter & Sort Controls */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          <div className="relative lg:col-span-2">
            <Search className="w-3.5 h-3.5 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search by Customer ID..."
              aria-label="Search by Customer ID"
              className="rs-input pl-8"
            />
          </div>
          <select
            value={riskFilter}
            onChange={(e) => {
              setRiskFilter(e.target.value);
              setPage(1);
            }}
            aria-label="Filter by risk category"
            className="rs-input"
          >
            <option value="ALL">All Risk Categories</option>
            <option value="High">High Risk</option>
            <option value="Medium">Medium Risk</option>
            <option value="Low">Low Risk</option>
            <option value="Safe">Safe</option>
          </select>
          <select
            value={segmentFilter}
            onChange={(e) => {
              setSegmentFilter(e.target.value);
              setPage(1);
            }}
            aria-label="Filter by segment"
            className="rs-input"
          >
            <option value="ALL">All Segments</option>
            {(listData?.available_segments || []).map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
          <div className="flex items-center gap-2">
            <select
              value={sortBy}
              onChange={(e) => {
                setSortBy(e.target.value);
                setPage(1);
              }}
              aria-label="Sort customers by"
              className="rs-input flex-1"
            >
              <option value="churn_probability">Sort: Churn Prob.</option>
              <option value="value_indicator">Sort: Customer Value</option>
              <option value="customer_id">Sort: Customer ID</option>
            </select>
            <button
              type="button"
              onClick={() => setSortDir((d) => (d === 'desc' ? 'asc' : 'desc'))}
              title={`Direction: ${sortDir.toUpperCase()}`}
              className="rs-btn-secondary px-3 py-2"
            >
              <ArrowUpDown className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        {loading && (
          <StateNotice type="loading" message="Loading paginated customer records..." />
        )}

        {!loading && error && (
          <StateNotice type="error" title="Unable to Load Customers" message={error} />
        )}

        {!loading && !error && listData?.customers?.length === 0 && (
          <StateNotice
            type="empty"
            title="No Matching Customers"
            message="No customer records match your current search or filter criteria."
          />
        )}

        {!loading && !error && listData?.customers?.length > 0 && (
          <>
            <div className="overflow-x-auto rounded-xl border border-slate-800">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="bg-slate-900/90 border-b border-slate-800 text-slate-400 font-semibold uppercase text-[10px]">
                    <th className="py-2.5 px-3">Customer ID</th>
                    <th className="py-2.5 px-3">Key Attributes</th>
                    <th className="py-2.5 px-3">Churn Prob.</th>
                    <th className="py-2.5 px-3">Risk</th>
                    <th className="py-2.5 px-3">Segment</th>
                    <th className="py-2.5 px-3">Value (INR)</th>
                    <th className="py-2.5 px-3">Recommended Action</th>
                    <th className="py-2.5 px-3 text-right">Inspect</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {listData.customers.map((c) => (
                    <tr
                      key={c.customer_id}
                      onClick={() => openCustomerDetail(c.customer_id)}
                      className="hover:bg-slate-800/50 cursor-pointer transition-colors"
                    >
                      <td className="py-2.5 px-3 font-bold text-cyan-300 whitespace-nowrap">{c.customer_id}</td>
                      <td className="py-2.5 px-3 text-slate-300 max-w-xs truncate">
                        {Object.entries(c.attributes || {})
                          .map(([k, v]) => `${k}: ${v}`)
                          .join(' • ')}
                      </td>
                      <td className="py-2.5 px-3 font-bold text-white whitespace-nowrap">{c.churn_probability}%</td>
                      <td className="py-2.5 px-3 whitespace-nowrap">
                        <StatusBadge variant={riskBadgeVariant(c.risk_category)}>{c.risk_category}</StatusBadge>
                      </td>
                      <td className="py-2.5 px-3 text-slate-300 whitespace-nowrap">{c.segment}</td>
                      <td className="py-2.5 px-3 text-slate-200 whitespace-nowrap">
                        {c.value_indicator != null ? fmtMoney(c.value_indicator, 0) : 'Unavailable'}
                      </td>
                      <td className="py-2.5 px-3 text-slate-300 max-w-xs truncate">{c.recommended_action}</td>
                      <td className="py-2.5 px-3 text-right whitespace-nowrap">
                        <span className="text-cyan-400 font-semibold hover:underline">Details →</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Pagination Footer */}
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 pt-2 text-xs text-slate-400">
              <span>
                Page <strong className="text-white">{listData.page}</strong> of{' '}
                <strong className="text-white">{listData.total_pages}</strong> ({listData.filtered_count.toLocaleString()} matching records)
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={listData.page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="rs-btn-secondary py-1.5 px-3"
                >
                  <ChevronLeft className="w-3.5 h-3.5" />
                  <span>Previous</span>
                </button>
                <button
                  type="button"
                  disabled={listData.page >= listData.total_pages}
                  onClick={() => setPage((p) => Math.min(listData.total_pages, p + 1))}
                  className="rs-btn-secondary py-1.5 px-3"
                >
                  <span>Next</span>
                  <ChevronRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          </>
        )}
      </ChartCard>
    </motion.div>
  );
};

export default Customers;
