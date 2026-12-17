import React, { useState, useEffect } from 'react';
import axios from 'axios';
import { motion } from 'framer-motion';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Database,
  IndianRupee,
  Loader2,
  ShieldAlert,
  Sparkles,
  TrendingUp,
  Users,
} from 'lucide-react';
import RiskGauge from '../components/RiskGauge';
import RiskDistributionChart from '../charts/RiskDistributionChart';
import {
  ChartCard,
  KpiCard,
  PageHeader,
  StateNotice,
  StatusBadge,
} from '../components/ui/DesignSystem';
import { formatReportingMoney, isInrReady } from '../utils/currency';

const Dashboard = ({
  dashboardData,
  activeDataset,
  activePrediction,
  recentPredictions: appRecentPredictions,
  onResetOverview,
  onNavigateToPrediction,
  onNavigateToSetup,
  onRefreshDashboard,
  userRole = 'admin',
}) => {
  const canManageCampaigns = ['admin', 'manager'].includes(userRole);
  const canUploadOrSwitchDataset = ['admin', 'analyst'].includes(userRole);
  const curCtx = dashboardData?.currency_context ?? dashboardData?.clv_analysis?.currency_context ?? null;
  const activeCurrency = curCtx?.display_currency ?? dashboardData?.currency ?? dashboardData?.clv_analysis?.currency ?? null;
  const inrReady = isInrReady(curCtx || activeCurrency);
  const formatMoney = (amount, _currency, digits = 2) => formatReportingMoney(amount, curCtx || activeCurrency, digits);

  const clv = dashboardData?.clv_analysis;
  const rar = dashboardData?.rar_analysis;
  const seg = dashboardData?.segmentation_analysis;
  const recs = dashboardData?.recommendation_analysis;
  const defaults = clv?.illustrative_defaults;

  const [dsCurrencyInput, setDsCurrencyInput] = useState(activeDataset?.mode !== 'custom' ? 'USD' : '');
  const [repCurrencyInput, setRepCurrencyInput] = useState('INR');
  const [exchangeRateInput, setExchangeRateInput] = useState('');
  const [effectiveDateInput, setEffectiveDateInput] = useState(new Date().toISOString().slice(0, 10));
  const [confirmCurrency, setConfirmCurrency] = useState(false);
  const [savingCurrency, setSavingCurrency] = useState(false);
  const [currencyError, setCurrencyError] = useState(null);
  const [currencySuccess, setCurrencySuccess] = useState(null);

  useEffect(() => {
    if (curCtx) {
      setDsCurrencyInput(curCtx.dataset_currency || (activeDataset?.mode !== 'custom' ? 'USD' : ''));
      setRepCurrencyInput(curCtx.reporting_currency || 'INR');
      setExchangeRateInput(curCtx.exchange_rate != null ? String(curCtx.exchange_rate) : '');
      if (curCtx.effective_date) setEffectiveDateInput(curCtx.effective_date);
      setConfirmCurrency(Boolean(curCtx.conversion_applied && curCtx.conversion_status === 'converted'));
    } else if (activeDataset?.mode !== 'custom') {
      setDsCurrencyInput('USD');
      setRepCurrencyInput('INR');
    }
  }, [curCtx?.dataset_currency, curCtx?.reporting_currency, curCtx?.exchange_rate, activeDataset?.datasetId, activeDataset?.mode]);

  const handleSaveCurrencyConfig = async (e) => {
    e.preventDefault();
    setCurrencyError(null);
    setCurrencySuccess(null);
    if (!confirmCurrency) {
      setCurrencyError('Please confirm the currency and exchange rate before applying conversion.');
      return;
    }
    setSavingCurrency(true);
    try {
      const url =
        activeDataset?.mode === 'custom' && activeDataset?.datasetId
          ? `/api/datasets/${activeDataset.datasetId}/currency-config`
          : '/api/currency/config';
      const res = await axios.post(url, {
        dataset_currency: dsCurrencyInput || (activeDataset?.mode !== 'custom' ? 'USD' : null),
        reporting_currency: repCurrencyInput || 'INR',
        exchange_rate: dsCurrencyInput === repCurrencyInput ? 1.0 : Number(exchangeRateInput),
        effective_date: effectiveDateInput,
        confirmed_by_manager: true,
      });
      if (res.data?.status !== 'success') {
        throw new Error(res.data?.message || 'Failed to save currency configuration.');
      }
      setCurrencySuccess(
        `Reporting currency updated (${res.data?.currency_context?.conversion_direction || 'INR'} @ ${res.data?.currency_context?.exchange_rate ?? 1}).`
      );
      if (onRefreshDashboard) await onRefreshDashboard();
    } catch (err) {
      setCurrencyError(err?.response?.data?.message || err?.message || 'Currency configuration failed.');
    } finally {
      setSavingCurrency(false);
    }
  };

  const [segFilter, setSegFilter] = useState('ALL');
  const [riskFilter, setRiskFilter] = useState('ALL');
  const [recPriorityFilter, setRecPriorityFilter] = useState('ALL');
  const [recSegmentFilter, setRecSegmentFilter] = useState('ALL');
  const [recTypeFilter, setRecTypeFilter] = useState('ALL');

  const [campaignMeta, setCampaignMeta] = useState(null);
  const [campaignNameInput, setCampaignNameInput] = useState('');
  const [campaignSegmentInput, setCampaignSegmentInput] = useState('High-Value, High-Risk');
  const [campaignTypeInput, setCampaignTypeInput] = useState('Proactive Support Outreach');
  const [campaignCostPerCustInput, setCampaignCostPerCustInput] = useState('500');
  const [campaignFixedCostInput, setCampaignFixedCostInput] = useState('0');
  const [campaignSuccessRatePctInput, setCampaignSuccessRatePctInput] = useState('25');
  const [campaignHorizonInput, setCampaignHorizonInput] = useState('12');
  const [campaignPreview, setCampaignPreview] = useState(null);
  const [campaignBusy, setCampaignBusy] = useState(false);
  const [campaignError, setCampaignError] = useState(null);

  const loadCampaigns = async () => {
    try {
      const url =
        activeDataset?.mode === 'custom' && activeDataset?.datasetId
          ? `/api/datasets/${activeDataset.datasetId}/campaigns`
          : '/api/campaigns';
      const res = await axios.get(url);
      if (res.data?.status === 'success') {
        setCampaignMeta(res.data);
        if (res.data.clv_config?.horizon_months) {
          setCampaignHorizonInput(String(res.data.clv_config.horizon_months));
        }
      }
    } catch {
      // Leave null if model is not trained yet
    }
  };

  useEffect(() => {
    setCampaignPreview(null);
    setCampaignError(null);
    if (canManageCampaigns) {
      loadCampaigns();
    }
  }, [activeDataset?.datasetId, activeDataset?.mode, activeCurrency, clv?.projected_clv_available, canManageCampaigns]);

  const buildCampaignPayload = () => ({
    campaign_name: campaignNameInput,
    target_segment: campaignSegmentInput,
    campaign_type: campaignTypeInput,
    cost_per_customer: Number(campaignCostPerCustInput),
    fixed_cost: Number(campaignFixedCostInput || 0),
    expected_success_rate: Number(campaignSuccessRatePctInput) / 100.0,
    planning_horizon_months: Number(campaignHorizonInput),
    currency: activeCurrency || null,
  });

  const handlePreviewCampaign = async (e) => {
    e.preventDefault();
    setCampaignError(null);
    setCampaignBusy(true);
    try {
      const url =
        activeDataset?.mode === 'custom' && activeDataset?.datasetId
          ? `/api/datasets/${activeDataset.datasetId}/campaigns/preview`
          : '/api/campaigns/preview';
      const res = await axios.post(url, buildCampaignPayload());
      if (res.data?.status !== 'success') {
        throw new Error(res.data?.message || 'Campaign preview failed.');
      }
      setCampaignPreview(res.data.scenario);
    } catch (err) {
      setCampaignError(err?.response?.data?.message || err?.message || 'Campaign preview failed.');
    } finally {
      setCampaignBusy(false);
    }
  };

  const handleSaveCampaign = async () => {
    setCampaignError(null);
    setCampaignBusy(true);
    try {
      const url =
        activeDataset?.mode === 'custom' && activeDataset?.datasetId
          ? `/api/datasets/${activeDataset.datasetId}/campaigns`
          : '/api/campaigns';
      const res = await axios.post(url, buildCampaignPayload());
      if (res.data?.status !== 'success') {
        throw new Error(res.data?.message || 'Saving campaign scenario failed.');
      }
      setCampaignPreview(res.data.scenario);
      await loadCampaigns();
    } catch (err) {
      setCampaignError(err?.response?.data?.message || err?.message || 'Saving campaign scenario failed.');
    } finally {
      setCampaignBusy(false);
    }
  };

  const [marginInput, setMarginInput] = useState('0.60');
  const [horizonInput, setHorizonInput] = useState('12');
  const [currencyInput, setCurrencyInput] = useState('INR');
  const [confirmClv, setConfirmClv] = useState(false);
  const [savingClv, setSavingClv] = useState(false);
  const [clvError, setClvError] = useState(null);
  const [clvSuccess, setClvSuccess] = useState(null);

  useEffect(() => {
    const resolvedReportingCur = activeCurrency || curCtx?.reporting_currency || 'INR';
    if (clv?.clv_config) {
      setMarginInput(String(clv.clv_config.margin));
      setHorizonInput(String(clv.clv_config.horizon_months));
      setCurrencyInput(resolvedReportingCur);
      setConfirmClv(true);
    } else if (defaults) {
      setMarginInput(String(defaults.illustrative_margin));
      setHorizonInput(String(defaults.illustrative_horizon_months));
      setCurrencyInput(resolvedReportingCur);
      setConfirmClv(false);
    }
  }, [clv?.dataset_id, clv?.industry, clv?.clv_config?.margin, activeCurrency, curCtx?.reporting_currency]);

  const handleSaveClvConfig = async (e) => {
    e.preventDefault();
    setClvError(null);
    setClvSuccess(null);
    if (!confirmClv) {
      setClvError('Please confirm the financial assumptions before computing forward-looking CLV.');
      return;
    }
    setSavingClv(true);
    try {
      const url =
        activeDataset?.mode === 'custom' && activeDataset?.datasetId
          ? `/api/datasets/${activeDataset.datasetId}/clv-config`
          : '/api/clv/config';
      const sourceDatasetCurrency =
        curCtx?.dataset_currency ||
        clv?.clv_config?.currency ||
        (activeDataset?.mode !== 'custom' ? 'USD' : (currencyInput || null));
      const res = await axios.post(url, {
        confirmed_by_manager: true,
        margin: Number(marginInput),
        horizon_months: Number(horizonInput),
        currency: sourceDatasetCurrency,
        reporting_currency: currencyInput || 'INR',
      });
      if (res.data?.status !== 'success') {
        throw new Error(res.data?.message || 'Failed to save CLV assumptions.');
      }
      setClvSuccess('CLV financial assumptions confirmed and updated.');
      if (onRefreshDashboard) await onRefreshDashboard();
    } catch (err) {
      setClvError(err?.response?.data?.message || err?.message || 'Failed to update CLV assumptions.');
    } finally {
      setSavingClv(false);
    }
  };

  // Real backend metrics (null when unavailable)
  const totalCustomers = dashboardData?.total_customers ?? null;
  const totalFeatures = dashboardData?.total_features ?? null;
  const churnRate = dashboardData?.churn_rate ?? null;
  const dataQuality = dashboardData?.data_quality ?? null;
  const averageRisk = dashboardData?.average_risk ?? null;
  const selectedModel = dashboardData?.selected_model ?? 'Not trained yet';
  const totalRevenueAtRisk = dashboardData?.total_revenue_at_risk ?? null;
  const averageRevenueAtRisk = dashboardData?.average_revenue_at_risk ?? null;
  const annualRevenueAtRisk =
    dashboardData?.annual_revenue_at_risk ?? (totalRevenueAtRisk != null ? totalRevenueAtRisk * 12 : null);
  const customerSegments = dashboardData?.customer_segments ?? null;
  const highRiskCount = customerSegments ? (customerSegments.High ?? 0) : null;

  const recentPredictionsList =
    appRecentPredictions && appRecentPredictions.length > 0
      ? appRecentPredictions
      : (dashboardData?.recent_predictions || []);

  const isCustom = Boolean(activePrediction);
  const gaugeScore = isCustom ? activePrediction.risk_score : (averageRisk ?? 0);
  const getRiskLabel = (score) => {
    if (score == null) return 'Not trained yet';
    if (score <= 25) return 'Safe Customers';
    if (score <= 50) return 'Low Risk';
    if (score <= 75) return 'Medium Risk';
    return 'High Risk';
  };
  const gaugeLevel = isCustom ? activePrediction.risk_level : getRiskLabel(averageRisk);
  const gaugeSubtitle = isCustom
    ? `Predicted Customer Risk Score (${activePrediction.prediction})`
    : (totalCustomers != null ? `Based on ${totalCustomers.toLocaleString()} customer records` : 'Model not trained yet');

  const monthlyCharges = activePrediction?.monthly_charges ?? activePrediction?.customer_data?.['Monthly Charges'] ?? null;
  const probaRatio =
    activePrediction?.probability != null
      ? parseFloat(activePrediction.probability) / 100
      : (activePrediction?.risk_score != null ? activePrediction.risk_score / 100 : null);
  const customRevenueAtRisk =
    activePrediction?.revenue_at_risk ?? (monthlyCharges != null && probaRatio != null ? monthlyCharges * probaRatio : null);
  const customAnnualRevenueAtRisk =
    activePrediction?.annual_revenue_at_risk ?? (customRevenueAtRisk != null ? customRevenueAtRisk * 12 : null);

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      className="space-y-6 pb-12 max-w-7xl mx-auto"
    >
      {/* 1. PAGE HEADER */}
      <PageHeader
        eyebrow="Executive Retention Overview"
        title="RetainSense Dashboard"
        subtitle="Real-time churn risk intelligence, INR financial exposure, customer segmentation, and retention decision support."
        badges={
          <>
            <StatusBadge variant="info">
              <Database className="w-3 h-3" />
              {activeDataset?.mode === 'custom'
                ? `${activeDataset.industryName} • ${activeDataset.datasetId}`
                : 'Telecommunications • ibm_telco_default'}
            </StatusBadge>
            <StatusBadge variant="violet">
              <Cpu className="w-3 h-3" />
              Model: {selectedModel}
            </StatusBadge>
            <StatusBadge variant={inrReady ? 'success' : 'warning'}>
              <IndianRupee className="w-3 h-3" />
              {inrReady ? 'Reporting: INR (₹)' : 'INR Conversion Pending'}
            </StatusBadge>
          </>
        }
        actions={
          <>
            {canUploadOrSwitchDataset && onNavigateToSetup && (
              <button type="button" onClick={onNavigateToSetup} className="rs-btn-secondary">
                <Database className="w-3.5 h-3.5 text-cyan-400" />
                <span>{activeDataset?.mode === 'custom' ? 'Switch Dataset' : 'Upload Dataset'}</span>
              </button>
            )}
            <button type="button" onClick={onNavigateToPrediction} className="rs-btn-primary">
              <Sparkles className="w-3.5 h-3.5" />
              <span>Predict Customer Risk</span>
            </button>
          </>
        }
      />

      {!activeDataset ? (
        <StateNotice
          type="empty"
          title="No Active Dataset for Your Organization"
          message={
            canUploadOrSwitchDataset
              ? 'Your organization has no trained datasets yet. Open Datasets to upload and train your first dataset.'
              : 'Your organization has no trained datasets yet. Ask an Admin or Analyst to upload and train a dataset.'
          }
        />
      ) : !dashboardData && (
        <StateNotice
          type="loading"
          title="Loading Dashboard Metrics"
          message="Fetching dataset summary, churn risk breakdown, and financial analytics from the backend..."
        />
      )}

      {dashboardData && totalCustomers === 0 && (
        <StateNotice
          type="empty"
          title="Empty Dataset"
          message="The selected dataset currently has 0 customer records. Upload a populated dataset to compute churn metrics."
        />
      )}

      {/* MANDATORY INR CONVERSION WARNING */}
      {dashboardData && dashboardData?.financial_available !== false && !inrReady && (
        <StateNotice
          type="warning"
          title="INR (₹) Conversion Configuration Required"
          message={
            curCtx?.conversion_unavailable_reason ||
            'All user-facing financial values are reported in Indian Rupees (INR ₹). Confirm the dataset currency and exchange rate in Financial Currency & Exchange-Rate Settings below.'
          }
        />
      )}

      {/* 2. EXECUTIVE KPI GRID */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <KpiCard
          label="Total Customers"
          value={totalCustomers != null ? totalCustomers.toLocaleString() : 'N/A'}
          subvalue={
            totalFeatures != null
              ? `${totalFeatures} features • Data quality ${dataQuality != null ? `${dataQuality}%` : 'N/A'}`
              : 'Model not trained yet'
          }
          icon={Users}
          accent="blue"
        />
        <KpiCard
          label="Observed Churn Rate"
          value={churnRate != null ? `${churnRate}%` : 'N/A'}
          subvalue={averageRisk != null ? `Mean predicted risk: ${averageRisk}%` : 'Awaiting evaluation'}
          icon={Activity}
          accent="violet"
        />
        <KpiCard
          label="High-Risk Customers"
          value={highRiskCount != null ? highRiskCount.toLocaleString() : 'N/A'}
          subvalue={
            customerSegments
              ? `Med ${(customerSegments.Medium ?? 0).toLocaleString()} • Low ${(customerSegments.Low ?? 0).toLocaleString()} • Safe ${(customerSegments.Safe ?? 0).toLocaleString()}`
              : 'Risk segments unavailable'
          }
          icon={AlertTriangle}
          accent="rose"
        />
        <KpiCard
          label={isCustom ? 'Customer Monthly RaR' : 'Monthly Revenue at Risk'}
          value={
            dashboardData?.financial_available === false
              ? 'Unavailable'
              : formatMoney(isCustom ? customRevenueAtRisk : totalRevenueAtRisk, activeCurrency)
          }
          subvalue={
            dashboardData?.financial_available === false
              ? 'Required revenue fields missing'
              : `Annualized: ${formatMoney(isCustom ? customAnnualRevenueAtRisk : annualRevenueAtRisk, activeCurrency)}`
          }
          icon={IndianRupee}
          accent="cyan"
        />
      </div>

      {/* 3. CORE VISUALS: CHURN RISK GAUGE + RISK DISTRIBUTION CHART & BREAKDOWN */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
        <ChartCard
          className="lg:col-span-6 flex flex-col justify-between"
          title={isCustom ? 'Customer-Specific Risk Score' : 'Average Customer Churn Risk'}
          subtitle={gaugeSubtitle}
          badge={
            <StatusBadge variant="violet">
              <Cpu className="w-3 h-3" />
              {selectedModel}
            </StatusBadge>
          }
        >
          <div className="flex items-center justify-center py-2">
            <RiskGauge
              dark={true}
              score={gaugeScore}
              riskLevel={gaugeLevel}
              subtitle={gaugeSubtitle}
              isCustomPrediction={isCustom}
              onReset={onResetOverview}
            />
          </div>
          {isCustom && (
            <div className="p-3.5 rounded-xl bg-slate-950/70 border border-slate-800 grid grid-cols-3 gap-2 text-center text-xs">
              <div>
                <p className="text-[10px] font-bold uppercase text-slate-500">Monthly Charge</p>
                <p className="font-bold text-slate-100 mt-0.5">{formatMoney(monthlyCharges, activeCurrency)}</p>
              </div>
              <div>
                <p className="text-[10px] font-bold uppercase text-slate-500">Monthly RaR</p>
                <p className="font-bold text-cyan-300 mt-0.5">{formatMoney(customRevenueAtRisk, activeCurrency)}</p>
              </div>
              <div>
                <p className="text-[10px] font-bold uppercase text-slate-500">Annual Impact</p>
                <p className="font-bold text-slate-100 mt-0.5">{formatMoney(customAnnualRevenueAtRisk, activeCurrency)}</p>
              </div>
            </div>
          )}
        </ChartCard>

        <ChartCard
          className="lg:col-span-6 flex flex-col justify-between"
          title="Churn Risk Distribution"
          subtitle="Customer breakdown across Safe, Low, Medium, and High risk tiers"
          badge={<StatusBadge variant="neutral">Full Population</StatusBadge>}
        >
          <RiskDistributionChart dark={true} counts={customerSegments} />
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 pt-2">
            {[
              ['Safe', customerSegments?.Safe, 'text-emerald-300 border-emerald-500/30 bg-emerald-500/10'],
              ['Low', customerSegments?.Low, 'text-amber-300 border-amber-500/30 bg-amber-500/10'],
              ['Medium', customerSegments?.Medium, 'text-orange-300 border-orange-500/30 bg-orange-500/10'],
              ['High', customerSegments?.High, 'text-rose-300 border-rose-500/30 bg-rose-500/10'],
            ].map(([label, val, cls]) => (
              <div key={label} className={`p-2.5 rounded-xl border text-center ${cls}`}>
                <p className="text-[10px] font-bold uppercase">{label}</p>
                <p className="text-base font-extrabold font-['Outfit'] mt-0.5">
                  {val != null ? Number(val).toLocaleString() : 'N/A'}
                </p>
              </div>
            ))}
          </div>
        </ChartCard>
      </div>

      {/* 4. FINANCIAL CURRENCY & EXCHANGE-RATE SETTINGS */}
      {dashboardData && (
        <ChartCard
          title="Financial Currency & Exchange-Rate Settings"
          subtitle={`Source dataset values are preserved; conversion to ${repCurrencyInput || 'INR'} uses a manager-confirmed rate.`}
          badge={
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge variant="neutral">
                Dataset: {curCtx?.dataset_currency || (activeDataset?.mode !== 'custom' ? 'USD' : 'Unknown')}
              </StatusBadge>
              <StatusBadge variant={inrReady ? 'success' : 'warning'}>
                Display: {activeCurrency || 'INR (Pending Rate)'}
              </StatusBadge>
              {curCtx?.conversion_status === 'converted' && (
                <StatusBadge variant="info">
                  {curCtx.conversion_direction} @ {curCtx.exchange_rate}
                </StatusBadge>
              )}
            </div>
          }
        >
          {currencyError && <StateNotice type="error" message={currencyError} />}
          {currencySuccess && <StateNotice type="success" message={currencySuccess} />}

          <form onSubmit={handleSaveCurrencyConfig} className="grid grid-cols-1 sm:grid-cols-4 gap-3 text-xs">
            <div>
              <label className="block text-[11px] font-semibold text-slate-400 mb-1">Dataset Currency</label>
              <select
                value={dsCurrencyInput}
                onChange={(e) => setDsCurrencyInput(e.target.value)}
                className="rs-input"
              >
                <option value="">Select Source Currency</option>
                <option value="USD">USD (Source Dataset)</option>
                <option value="INR">INR (₹)</option>
                <option value="EUR">EUR (€)</option>
                <option value="GBP">GBP (£)</option>
              </select>
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-400 mb-1">Reporting Currency</label>
              <select
                value={repCurrencyInput}
                onChange={(e) => setRepCurrencyInput(e.target.value)}
                className="rs-input"
              >
                <option value="INR">INR (₹) — Default</option>
              </select>
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                Exchange Rate ({dsCurrencyInput || 'SRC'} → {repCurrencyInput || 'INR'})
              </label>
              <input
                type="number"
                step="0.0001"
                min="0.0001"
                placeholder={dsCurrencyInput === repCurrencyInput ? '1.0' : 'e.g. 84.0'}
                disabled={dsCurrencyInput === repCurrencyInput && dsCurrencyInput !== ''}
                value={dsCurrencyInput === repCurrencyInput && dsCurrencyInput !== '' ? '1.0' : exchangeRateInput}
                onChange={(e) => setExchangeRateInput(e.target.value)}
                className="rs-input disabled:opacity-50"
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-400 mb-1">Effective Date</label>
              <input
                type="date"
                value={effectiveDateInput}
                onChange={(e) => setEffectiveDateInput(e.target.value)}
                className="rs-input"
              />
            </div>

            <div className="sm:col-span-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 pt-1">
              <label className="flex items-center space-x-2 text-xs text-slate-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={confirmCurrency}
                  onChange={(e) => setConfirmCurrency(e.target.checked)}
                  className="rounded border-slate-600 bg-slate-900 text-cyan-500"
                />
                <span>I confirm the dataset currency and exchange rate for INR reporting conversion.</span>
              </label>
              <button type="submit" disabled={savingCurrency} className="rs-btn-primary self-start sm:self-auto">
                {savingCurrency ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <CheckCircle2 className="w-3.5 h-3.5" />}
                <span>{savingCurrency ? 'Applying...' : 'Apply Reporting Currency'}</span>
              </button>
            </div>
          </form>
        </ChartCard>
      )}

      {/* 5. REVENUE AT RISK BREAKDOWN */}
      {dashboardData && (
        <ChartCard
          title="Revenue at Risk (Exposure Breakdown)"
          subtitle={rar?.methodology?.revenue_basis_name || 'Industry-adaptive expected revenue exposure'}
          badge={
            <StatusBadge variant={rar?.revenue_at_risk_available ? 'info' : 'neutral'}>
              {rar?.revenue_at_risk_available ? 'Exposure Estimated' : 'RaR Unavailable'}
            </StatusBadge>
          }
        >
          {!rar?.revenue_at_risk_available ? (
            <StateNotice
              type="empty"
              message={rar?.revenue_at_risk_unavailable_reason || 'Required revenue fields are not present in this dataset.'}
            />
          ) : (
            <div className="space-y-4">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div className="p-3.5 rounded-xl rs-surface-muted">
                  <span className="text-[10px] font-bold text-slate-400 uppercase">Monthly Revenue at Risk</span>
                  <p className="text-lg font-extrabold text-cyan-300 font-['Outfit'] mt-0.5">
                    {formatMoney(rar.summary?.total_monthly_revenue_at_risk, activeCurrency)}
                  </p>
                </div>
                <div className="p-3.5 rounded-xl rs-surface-muted">
                  <span className="text-[10px] font-bold text-slate-400 uppercase">Exposed Customers (≥50%)</span>
                  <p className="text-lg font-extrabold text-white font-['Outfit'] mt-0.5">
                    {rar.summary?.exposed_customer_count?.toLocaleString() ?? 'N/A'} / {rar.summary?.customer_count?.toLocaleString() ?? 'N/A'}
                  </p>
                </div>
                <div className="p-3.5 rounded-xl rs-surface-muted">
                  <span className="text-[10px] font-bold text-slate-400 uppercase">
                    {rar.horizon_exposure_available ? `Horizon RaR (${rar.summary?.horizon_months}m)` : 'Horizon RaR'}
                  </span>
                  <p className="text-lg font-extrabold text-blue-300 font-['Outfit'] mt-0.5">
                    {rar.horizon_exposure_available
                      ? formatMoney(rar.summary?.total_horizon_revenue_at_risk, activeCurrency, 0)
                      : 'Pending Confirmation'}
                  </p>
                </div>
                <div className="p-3.5 rounded-xl rs-surface-muted">
                  <span className="text-[10px] font-bold text-slate-400 uppercase">Contribution at Risk</span>
                  <p className="text-lg font-extrabold text-emerald-300 font-['Outfit'] mt-0.5">
                    {rar.contribution_at_risk_available
                      ? formatMoney(rar.summary?.total_contribution_at_risk, activeCurrency, 0)
                      : 'Pending Confirmation'}
                  </p>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                {(rar.risk_tier_exposure || []).map((tier) => (
                  <div key={tier.tier} className="p-3 rounded-xl rs-surface-muted text-xs">
                    <div className="flex items-center justify-between font-bold text-slate-200">
                      <span>{tier.tier}</span>
                      <span className="text-slate-400">{tier.customer_count.toLocaleString()}</span>
                    </div>
                    <p className="text-[11px] text-cyan-300 font-semibold mt-1">
                      Monthly RaR: {formatMoney(tier.monthly_revenue_at_risk, activeCurrency)}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </ChartCard>
      )}

      {/* 6. CUSTOMER LIFETIME VALUE (CLV) SECTION */}
      {dashboardData && (
        <ChartCard
          title="Customer Value & Scenario CLV Analysis"
          subtitle={clv?.methodology?.name || 'Observed historical revenue & manager-confirmed forward scenario CLV'}
          badge={
            <StatusBadge variant={clv?.projected_clv_available ? 'success' : 'warning'}>
              <TrendingUp className="w-3 h-3" />
              {clv?.projected_clv_available
                ? 'Manager-Confirmed Scenario CLV'
                : clv?.clv_available
                ? 'Historical Revenue Only'
                : 'CLV Unavailable'}
            </StatusBadge>
          }
        >
          {!clv?.clv_available ? (
            <StateNotice
              type="empty"
              message={clv?.clv_unavailable_reason || 'Required monetary and observation-period fields are not available for CLV estimation.'}
            />
          ) : (
            <div className="space-y-5">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div className="p-3.5 rounded-xl rs-surface-muted">
                  <span className="text-[10px] font-bold text-slate-400 uppercase">Observed Historical Revenue</span>
                  <p className="text-lg font-extrabold text-white font-['Outfit'] mt-0.5">
                    {formatMoney(clv.historical_summary?.total_historical_revenue, activeCurrency, 0)}
                  </p>
                </div>
                <div className="p-3.5 rounded-xl rs-surface-muted">
                  <span className="text-[10px] font-bold text-slate-400 uppercase">Avg Historical / Customer</span>
                  <p className="text-lg font-extrabold text-slate-200 font-['Outfit'] mt-0.5">
                    {formatMoney(clv.historical_summary?.average_historical_revenue, activeCurrency)}
                  </p>
                </div>
                <div className="p-3.5 rounded-xl rs-surface-muted">
                  <span className="text-[10px] font-bold text-slate-400 uppercase">Avg Forward-Looking CLV</span>
                  <p className="text-lg font-extrabold text-cyan-300 font-['Outfit'] mt-0.5">
                    {clv.projected_clv_available
                      ? formatMoney(clv.forward_looking_summary?.average_forward_looking_clv, activeCurrency)
                      : 'Pending Confirmation'}
                  </p>
                </div>
                <div className="p-3.5 rounded-xl rs-surface-muted">
                  <span className="text-[10px] font-bold text-slate-400 uppercase">Median Forward CLV</span>
                  <p className="text-lg font-extrabold text-emerald-300 font-['Outfit'] mt-0.5">
                    {clv.projected_clv_available
                      ? formatMoney(clv.forward_looking_summary?.median_forward_looking_clv, activeCurrency)
                      : 'Pending Confirmation'}
                  </p>
                </div>
              </div>

              <form onSubmit={handleSaveClvConfig} className="p-4 rounded-xl rs-surface-muted space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-bold text-slate-200">
                    Configure &amp; Confirm Financial Assumptions
                  </span>
                  {defaults && (
                    <span className="text-[10px] font-medium text-slate-400">
                      Illustrative placeholders: Margin {Math.round(defaults.illustrative_margin * 100)}%, Horizon {defaults.illustrative_horizon_months}m
                    </span>
                  )}
                </div>

                {clvError && <StateNotice type="error" message={clvError} />}
                {clvSuccess && <StateNotice type="success" message={clvSuccess} />}

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-400 mb-1">Contribution Margin (0–1)</label>
                    <input
                      type="number"
                      step="0.01"
                      min="0.01"
                      max="1"
                      value={marginInput}
                      onChange={(e) => setMarginInput(e.target.value)}
                      className="rs-input"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-400 mb-1">Planning Horizon (Months)</label>
                    <input
                      type="number"
                      step="1"
                      min="1"
                      max="120"
                      value={horizonInput}
                      onChange={(e) => setHorizonInput(e.target.value)}
                      className="rs-input"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-400 mb-1">Reporting Currency</label>
                    <select
                      value={currencyInput}
                      onChange={(e) => setCurrencyInput(e.target.value)}
                      className="rs-input"
                    >
                      <option value="INR">INR (₹)</option>
                      {activeCurrency && activeCurrency !== 'INR' && (
                        <option value={activeCurrency}>{activeCurrency}</option>
                      )}
                      <option value="">Unspecified</option>
                    </select>
                  </div>
                </div>

                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 pt-1">
                  <label className="flex items-center space-x-2 text-xs text-slate-300 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={confirmClv}
                      onChange={(e) => setConfirmClv(e.target.checked)}
                      className="rounded border-slate-600 bg-slate-900 text-cyan-500"
                    />
                    <span>I confirm these scenario assumptions for forward-looking CLV calculation.</span>
                  </label>
                  <button type="submit" disabled={savingClv} className="rs-btn-primary self-start sm:self-auto">
                    {savingClv ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <CheckCircle2 className="w-3.5 h-3.5" />}
                    <span>{savingClv ? 'Updating...' : 'Confirm & Compute Forward CLV'}</span>
                  </button>
                </div>
              </form>

              {clv.projected_clv_available && (
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                  <div className="space-y-2.5">
                    <h3 className="text-xs font-bold text-slate-300 uppercase tracking-wider">Forward Value Tier Distribution</h3>
                    <div className="grid grid-cols-2 gap-2.5">
                      {(clv.value_distribution || []).map((tier) => (
                        <div key={tier.tier} className="p-3 rounded-xl rs-surface-muted text-xs">
                          <div className="flex items-center justify-between font-bold text-slate-200">
                            <span>{tier.tier}</span>
                            <span className="text-cyan-400">{tier.count.toLocaleString()}</span>
                          </div>
                          <p className="text-[11px] text-slate-400 mt-0.5">
                            Avg Forward CLV: {formatMoney(tier.avg_clv, activeCurrency)}
                          </p>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="space-y-2.5">
                    <h3 className="text-xs font-bold text-slate-300 uppercase tracking-wider">Top Forward-Value Customers</h3>
                    <div className="overflow-x-auto rounded-xl border border-slate-800">
                      <table className="w-full text-left text-xs">
                        <thead>
                          <tr className="bg-slate-900/90 border-b border-slate-800 text-slate-400 font-semibold uppercase text-[10px]">
                            <th className="py-2 px-3">Customer</th>
                            <th className="py-2 px-3">Historical</th>
                            <th className="py-2 px-3">Forward CLV</th>
                            <th className="py-2 px-3">Risk</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-800/70">
                          {(clv.top_customers || []).slice(0, 5).map((cust) => (
                            <tr key={cust.customer_id} className="hover:bg-slate-800/40">
                              <td className="py-2 px-3 font-semibold text-slate-200">{cust.customer_id}</td>
                              <td className="py-2 px-3 text-slate-300">{formatMoney(cust.historical_revenue, activeCurrency, 0)}</td>
                              <td className="py-2 px-3 font-bold text-emerald-300">{formatMoney(cust.forward_looking_clv, activeCurrency, 0)}</td>
                              <td className="py-2 px-3 text-slate-300">{cust.churn_probability}%</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}
        </ChartCard>
      )}

      {/* 7. CUSTOMER SEGMENTATION & RETENTION PRIORITIZATION */}
      {seg && (
        <ChartCard
          title="Customer Segmentation & Retention Prioritization"
          subtitle={seg.value_basis ? `Value basis: ${seg.value_basis}` : 'Value × Risk segmentation'}
          badge={
            <StatusBadge variant={seg.segmentation_available ? 'info' : 'neutral'}>
              {seg.segmentation_available ? `${seg.classified_count?.toLocaleString()} Classified` : 'Unavailable'}
            </StatusBadge>
          }
        >
          {!seg.segmentation_available ? (
            <StateNotice type="empty" message={seg.unavailable_reason || 'Customer segmentation is unavailable for this dataset.'} />
          ) : (
            <div className="space-y-4">
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5">
                {(seg.segment_counts || []).map((s) => (
                  <div key={s.segment} className="p-3 rounded-xl rs-surface-muted text-xs">
                    <p className="text-[10px] font-bold text-slate-400 uppercase">{s.segment}</p>
                    <p className="text-lg font-extrabold text-white font-['Outfit'] mt-0.5">
                      {s.count.toLocaleString()}
                    </p>
                    <p className="text-[11px] text-cyan-400 font-semibold">{s.percentage}% of base</p>
                  </div>
                ))}
              </div>

              <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                <h3 className="text-xs font-bold text-slate-300 uppercase tracking-wider">
                  High-Priority Retention Queue
                </h3>
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <select value={segFilter} onChange={(e) => setSegFilter(e.target.value)} className="rs-input w-auto">
                    <option value="ALL">All Segments</option>
                    <option value="High-Value, High-Risk">High-Value, High-Risk</option>
                    <option value="High-Value, Low-Risk">High-Value, Low-Risk</option>
                    <option value="Low-Value, High-Risk">Low-Value, High-Risk</option>
                    <option value="Low-Value, Low-Risk">Low-Value, Low-Risk</option>
                  </select>
                  <select value={riskFilter} onChange={(e) => setRiskFilter(e.target.value)} className="rs-input w-auto">
                    <option value="ALL">All Risk Levels</option>
                    <option value="HIGH">High Risk (≥50%)</option>
                    <option value="LOW">Low Risk (&lt;50%)</option>
                  </select>
                </div>
              </div>

              <div className="overflow-x-auto rounded-xl border border-slate-800">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="bg-slate-900/90 border-b border-slate-800 text-slate-400 font-semibold uppercase text-[10px]">
                      <th className="py-2.5 px-3">Customer ID</th>
                      <th className="py-2.5 px-3">Segment</th>
                      <th className="py-2.5 px-3">Priority</th>
                      <th className="py-2.5 px-3">Churn Prob.</th>
                      <th className="py-2.5 px-3">Value</th>
                      <th className="py-2.5 px-3">Exposure</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {(seg.prioritized_customers || [])
                      .filter((c) => segFilter === 'ALL' || c.segment === segFilter)
                      .filter((c) =>
                        riskFilter === 'ALL' ? true : riskFilter === 'HIGH' ? c.churn_probability >= 50 : c.churn_probability < 50
                      )
                      .slice(0, 10)
                      .map((c) => (
                        <tr key={c.customer_id} className="hover:bg-slate-800/40">
                          <td className="py-2 px-3 font-semibold text-slate-200">{c.customer_id}</td>
                          <td className="py-2 px-3 text-slate-300">{c.segment}</td>
                          <td className="py-2 px-3 font-bold text-cyan-300">{c.prioritization_score}</td>
                          <td className="py-2 px-3 text-slate-300">{c.churn_probability}%</td>
                          <td className="py-2 px-3 text-slate-200">{formatMoney(c.value_indicator, activeCurrency, 0)}</td>
                          <td className="py-2 px-3 text-amber-300">
                            {c.revenue_exposure != null ? formatMoney(c.revenue_exposure, activeCurrency) : 'N/A'}
                          </td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </ChartCard>
      )}

      {/* 8. INTELLIGENT RETENTION RECOMMENDATIONS */}
      {canManageCampaigns && recs && (
        <ChartCard
          title="Intelligent Retention Recommendations"
          subtitle="Explainable decision-support actions grounded in customer risk, SHAP drivers, and industry attributes"
          badge={
            <StatusBadge variant="violet">
              <ShieldAlert className="w-3 h-3" />
              {recs.recommended_customer_count ?? 0} Customers Prioritized
            </StatusBadge>
          }
        >
          {!recs.recommendations_available ? (
            <StateNotice type="empty" message={recs.unavailable_reason || 'Retention recommendations are unavailable.'} />
          ) : (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <select value={recPriorityFilter} onChange={(e) => setRecPriorityFilter(e.target.value)} className="rs-input w-auto">
                  <option value="ALL">All Priorities</option>
                  <option value="Critical">Critical</option>
                  <option value="High">High</option>
                  <option value="Medium">Medium</option>
                  <option value="Low">Low</option>
                </select>
                <select value={recSegmentFilter} onChange={(e) => setRecSegmentFilter(e.target.value)} className="rs-input w-auto">
                  <option value="ALL">All Segments</option>
                  <option value="High-Value, High-Risk">High-Value, High-Risk</option>
                  <option value="Low-Value, High-Risk">Low-Value, High-Risk</option>
                  <option value="High-Value, Low-Risk">High-Value, Low-Risk</option>
                  <option value="Low-Value, Low-Risk">Low-Value, Low-Risk</option>
                </select>
                <select value={recTypeFilter} onChange={(e) => setRecTypeFilter(e.target.value)} className="rs-input w-auto">
                  <option value="ALL">All Action Categories</option>
                  {Object.keys(recs.category_counts || {}).map((cat) => (
                    <option key={cat} value={cat}>{cat}</option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {(recs.customer_recommendations || [])
                  .filter((r) => recPriorityFilter === 'ALL' || r.priority_level === recPriorityFilter)
                  .filter((r) => recSegmentFilter === 'ALL' || r.customer_segment === recSegmentFilter)
                  .filter((r) => recTypeFilter === 'ALL' || r.category === recTypeFilter)
                  .slice(0, 8)
                  .map((r, idx) => (
                    <div key={`${r.customer_id}-${idx}`} className="p-3.5 rounded-xl rs-surface-muted space-y-1.5 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-bold text-white">
                          {r.customer_id} • {r.suggested_action}
                        </span>
                        <StatusBadge
                          variant={
                            r.priority_level === 'Critical'
                              ? 'danger'
                              : r.priority_level === 'High'
                              ? 'warning'
                              : 'info'
                          }
                        >
                          {r.priority_level}
                        </StatusBadge>
                      </div>
                      <p className="text-slate-300">{r.reason}</p>
                      <p className="text-[11px] text-slate-400">
                        Risk: {r.churn_probability}% • {r.customer_segment} • Evidence: {r.confidence_level}
                      </p>
                    </div>
                  ))}
              </div>
            </div>
          )}
        </ChartCard>
      )}

      {/* 9. RETENTION CAMPAIGN COST-BENEFIT ANALYSIS */}
      {canManageCampaigns && (
      <ChartCard
        title="Retention Campaign Cost-Benefit Analysis"
        subtitle="Evaluate hypothetical retention campaign costs, net expected benefit, ROI, and break-even retention rate (scenario estimates only)"
        badge={<StatusBadge variant="info">{inrReady ? 'Reporting: INR (₹)' : 'INR Pending'}</StatusBadge>}
      >
        {!clv?.projected_clv_available ? (
          <StateNotice
            type="warning"
            title="Campaign Cost-Benefit Analysis Unavailable"
            message="Confirm contribution margin and planning horizon in the CLV section above to unlock forward-looking customer contribution values."
          />
        ) : (
          <div className="space-y-4">
            <form onSubmit={handlePreviewCampaign} className="p-4 rounded-xl rs-surface-muted space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                <div>
                  <label className="block text-[11px] font-semibold text-slate-400 mb-1">Campaign Name</label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. Q1 High-Risk Retention"
                    value={campaignNameInput}
                    onChange={(e) => setCampaignNameInput(e.target.value)}
                    className="rs-input"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-400 mb-1">Target Segment</label>
                  <select value={campaignSegmentInput} onChange={(e) => setCampaignSegmentInput(e.target.value)} className="rs-input">
                    {(campaignMeta?.target_segments || ['High-Value, High-Risk', 'Low-Value, High-Risk', 'All High-Risk', 'All Classified']).map((s) => (
                      <option key={s} value={s}>{s}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-400 mb-1">Campaign Type</label>
                  <select value={campaignTypeInput} onChange={(e) => setCampaignTypeInput(e.target.value)} className="rs-input">
                    {(campaignMeta?.campaign_types || ['Proactive Support Outreach', 'Discount / Pricing Offer', 'Contract Upgrade', 'Loyalty / Engagement Incentive', 'Payment Recovery / Renewal Reminder']).map((t) => (
                      <option key={t} value={t}>{t}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                    Cost per Customer ({activeCurrency || 'INR'})
                  </label>
                  <input
                    type="number"
                    min="0"
                    step="0.01"
                    required
                    value={campaignCostPerCustInput}
                    onChange={(e) => setCampaignCostPerCustInput(e.target.value)}
                    className="rs-input"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-400 mb-1">
                    Fixed Campaign Cost ({activeCurrency || 'INR'})
                  </label>
                  <input
                    type="number"
                    min="0"
                    step="0.01"
                    value={campaignFixedCostInput}
                    onChange={(e) => setCampaignFixedCostInput(e.target.value)}
                    className="rs-input"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-400 mb-1">Assumed Success Rate (%)</label>
                  <input
                    type="number"
                    min="0"
                    max="100"
                    step="0.1"
                    required
                    value={campaignSuccessRatePctInput}
                    onChange={(e) => setCampaignSuccessRatePctInput(e.target.value)}
                    className="rs-input"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-400 mb-1">Planning Horizon (Months)</label>
                  <input
                    type="number"
                    min="1"
                    max="120"
                    step="1"
                    required
                    value={campaignHorizonInput}
                    onChange={(e) => setCampaignHorizonInput(e.target.value)}
                    className="rs-input"
                  />
                </div>
                <div className="flex items-end gap-2">
                  <button type="submit" disabled={campaignBusy} className="rs-btn-secondary flex-1">
                    {campaignBusy ? 'Calculating...' : 'Preview'}
                  </button>
                  <button
                    type="button"
                    onClick={handleSaveCampaign}
                    disabled={campaignBusy || !campaignNameInput.trim()}
                    className="rs-btn-primary flex-1"
                  >
                    Save
                  </button>
                </div>
              </div>
              {campaignError && <StateNotice type="error" message={campaignError} />}
            </form>

            {campaignPreview && (
              campaignPreview.campaign_analysis_available ? (
                <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3">
                  <div className="p-3 rounded-xl rs-surface-muted">
                    <p className="text-[10px] font-bold uppercase text-slate-400">Targeted</p>
                    <p className="text-base font-extrabold text-white mt-1">
                      {campaignPreview.results.targeted_customers.toLocaleString()}
                    </p>
                  </div>
                  <div className="p-3 rounded-xl rs-surface-muted">
                    <p className="text-[10px] font-bold uppercase text-slate-400">Total Cost</p>
                    <p className="text-base font-extrabold text-white mt-1">
                      {formatMoney(campaignPreview.results.total_campaign_cost, campaignPreview.currency)}
                    </p>
                  </div>
                  <div className="p-3 rounded-xl rs-surface-muted">
                    <p className="text-[10px] font-bold uppercase text-slate-400">Retained (Est.)</p>
                    <p className="text-base font-extrabold text-slate-200 mt-1">
                      {campaignPreview.results.expected_retained_customers.toLocaleString()}
                    </p>
                  </div>
                  <div className="p-3 rounded-xl rs-surface-muted">
                    <p className="text-[10px] font-bold uppercase text-emerald-400">Retained Contrib.</p>
                    <p className="text-base font-extrabold text-emerald-300 mt-1">
                      {formatMoney(campaignPreview.results.expected_retained_contribution, campaignPreview.currency)}
                    </p>
                  </div>
                  <div className="p-3 rounded-xl rs-surface-muted">
                    <p className="text-[10px] font-bold uppercase text-slate-400">Net Benefit (Est.)</p>
                    <p className={`text-base font-extrabold mt-1 ${
                      campaignPreview.results.net_expected_benefit >= 0 ? 'text-emerald-300' : 'text-rose-300'
                    }`}>
                      {formatMoney(campaignPreview.results.net_expected_benefit, campaignPreview.currency)}
                    </p>
                  </div>
                  <div className="p-3 rounded-xl rs-surface-muted">
                    <p className="text-[10px] font-bold uppercase text-cyan-400">Estimated ROI</p>
                    <p className="text-base font-extrabold text-cyan-300 mt-1">
                      {campaignPreview.results.roi_pct != null ? `${campaignPreview.results.roi_pct}%` : 'N/A'}
                    </p>
                  </div>
                  <div className="p-3 rounded-xl rs-surface-muted">
                    <p className="text-[10px] font-bold uppercase text-violet-400">Break-Even Rate</p>
                    <p className="text-base font-extrabold text-violet-300 mt-1">
                      {campaignPreview.results.break_even_success_rate_pct != null
                        ? `${campaignPreview.results.break_even_success_rate_pct}%`
                        : 'N/A'}
                    </p>
                  </div>
                </div>
              ) : (
                <StateNotice type="warning" message={campaignPreview.unavailable_reason} />
              )
            )}

            {campaignMeta?.comparison?.scenarios?.length > 0 && (
              <div className="overflow-x-auto rounded-xl border border-slate-800">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="bg-slate-900/90 border-b border-slate-800 text-slate-400 font-semibold uppercase text-[10px]">
                      <th className="py-2.5 px-3">Scenario</th>
                      <th className="py-2.5 px-3">Segment</th>
                      <th className="py-2.5 px-3">Targeted</th>
                      <th className="py-2.5 px-3">Total Cost</th>
                      <th className="py-2.5 px-3">Retained Contrib.</th>
                      <th className="py-2.5 px-3">Net Benefit</th>
                      <th className="py-2.5 px-3">ROI</th>
                      <th className="py-2.5 px-3">Break-Even</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {campaignMeta.comparison.scenarios.map((sc) => (
                      <tr key={sc.scenario_id} className="hover:bg-slate-800/40">
                        <td className="py-2.5 px-3 font-semibold text-slate-200">{sc.campaign_name}</td>
                        <td className="py-2.5 px-3 text-slate-400">{sc.target_segment}</td>
                        <td className="py-2.5 px-3 text-slate-300">{sc.targeted_customers?.toLocaleString()}</td>
                        <td className="py-2.5 px-3 text-slate-300">{formatMoney(sc.total_campaign_cost, sc.currency)}</td>
                        <td className="py-2.5 px-3 text-slate-300">{formatMoney(sc.expected_retained_contribution, sc.currency)}</td>
                        <td className="py-2.5 px-3 font-bold text-white">{formatMoney(sc.net_expected_benefit, sc.currency)}</td>
                        <td className="py-2.5 px-3 font-semibold text-cyan-300">
                          {sc.roi_pct != null ? `${sc.roi_pct}%` : 'N/A'}
                        </td>
                        <td className="py-2.5 px-3 text-slate-300">
                          {sc.break_even_success_rate_pct != null ? `${sc.break_even_success_rate_pct}%` : 'N/A'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </ChartCard>
      )}

      {/* 10. RECENT PREDICTIONS */}
      <ChartCard
        title="Recent Customer Predictions"
        subtitle="Latest 5 customer churn inferences from this session"
      >
        <div className="overflow-x-auto rounded-xl border border-slate-800">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="bg-slate-900/90 border-b border-slate-800 text-slate-400 font-semibold uppercase text-[10px]">
                <th className="py-2.5 px-3">Customer ID</th>
                <th className="py-2.5 px-3">Prediction Result</th>
                <th className="py-2.5 px-3">Risk Score</th>
                <th className="py-2.5 px-3">Probability</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {recentPredictionsList.length === 0 ? (
                <tr>
                  <td colSpan={4} className="py-6 text-center text-slate-400 font-medium">
                    No predictions yet. Run a prediction to see results here.
                  </td>
                </tr>
              ) : (
                recentPredictionsList.map((row, idx) => {
                  const isChurn = row.prediction === 'Churn';
                  const displayLabel = row.prediction_result || (isChurn ? 'Likely to Churn' : 'Low Churn Risk');
                  return (
                    <tr key={idx} className="hover:bg-slate-800/40">
                      <td className="py-2.5 px-3 font-semibold text-slate-200">{row.customer_id}</td>
                      <td className="py-2.5 px-3">
                        <StatusBadge variant={isChurn ? 'danger' : 'success'}>
                          {displayLabel}
                        </StatusBadge>
                      </td>
                      <td className="py-2.5 px-3 font-bold text-white">{row.risk_score} / 100</td>
                      <td className="py-2.5 px-3 text-slate-300 font-medium">{row.probability}</td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </ChartCard>
    </motion.div>
  );
};

export default Dashboard;
