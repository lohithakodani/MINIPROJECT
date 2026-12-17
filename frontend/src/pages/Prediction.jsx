import React, { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  AlertCircle,
  BarChart2,
  Check,
  ChevronDown,
  ChevronUp,
  Database,
  Download,
  FileText,
  Gift,
  Headphones,
  IndianRupee,
  Mail,
  Package,
  RefreshCw,
  SlidersHorizontal,
  Sparkles,
  Users,
  Zap,
} from 'lucide-react';
import axios from 'axios';
import jsPDF from 'jspdf';
import RiskMeter from '../components/RiskMeter';
import DynamicForm from '../components/DynamicForm';
import {
  ChartCard,
  PageHeader,
  StateNotice,
  StatusBadge,
} from '../components/ui/DesignSystem';
import { formatPdfINR, formatReportingMoney, isInrReady } from '../utils/currency';

const INTERNET_ADDONS = [
  'Online Security',
  'Online Backup',
  'Device Protection',
  'Tech Support',
  'Streaming TV',
  'Streaming Movies',
];

const Prediction = ({ onPredictionSuccess, activePrediction, activeDataset, onNavigateToSetup, onNavigate }) => {
  const isCustomDataset = activeDataset?.mode === 'custom';
  const [customSchema, setCustomSchema] = useState(null);
  const [schemaLoading, setSchemaLoading] = useState(false);

  const [formData, setFormData] = useState({
    'Customer ID': '',
    'Gender': 'Female',
    'Senior Citizen': 'No',
    'Partner': 'Yes',
    'Dependents': 'No',
    'Tenure Months': 3,
    'Contract': 'Month-to-month',
    'Paperless Billing': 'Yes',
    'Payment Method': 'Electronic check',
    'Monthly Charges': 85.5,
    'Total Charges': 256.5,
    'Phone Service': 'Yes',
    'Multiple Lines': 'No',
    'Internet Service': 'Fiber optic',
    'Online Security': 'No',
    'Online Backup': 'No',
    'Device Protection': 'No',
    'Tech Support': 'No',
    'Streaming TV': 'No',
    'Streaming Movies': 'No',
  });

  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState(null);
  const [result, setResult] = useState(activePrediction || null);
  const [showAdvancedDetails, setShowAdvancedDetails] = useState(false);

  useEffect(() => {
    setResult(activePrediction || null);
    setErrorMsg(null);
  }, [activeDataset?.datasetId, activeDataset?.mode, activePrediction]);

  useEffect(() => {
    if (!isCustomDataset || !activeDataset?.industry) {
      setCustomSchema(null);
      return;
    }
    const fetchSchema = async () => {
      setSchemaLoading(true);
      try {
        const [schemaRes, dsRes] = await Promise.all([
          axios.get(`/api/industries/${activeDataset.industry}/schema`),
          activeDataset?.datasetId
            ? axios.get(`/api/datasets/${activeDataset.datasetId}`).catch(() => null)
            : Promise.resolve(null),
        ]);
        if (schemaRes.data?.status === 'success') {
          const baseSchema = schemaRes.data.schema;
          const selectedList = dsRes?.data?.metadata?.selected_features;
          if (Array.isArray(selectedList) && selectedList.length > 0) {
            const selectedSet = new Set(selectedList);
            const filteredCats = {};
            Object.entries(baseSchema.categorical_fields || {}).forEach(([k, v]) => {
              if (selectedSet.has(k)) filteredCats[k] = v;
            });
            setCustomSchema({
              ...baseSchema,
              categorical_fields: filteredCats,
              numeric_fields: (baseSchema.numeric_fields || []).filter((f) => selectedSet.has(f)),
              optional_fields: (baseSchema.optional_fields || []).filter((f) => selectedSet.has(f)),
            });
          } else {
            setCustomSchema(baseSchema);
          }
        }
      } catch (err) {
        setErrorMsg(err?.response?.data?.message || 'Unable to load industry schema.');
      } finally {
        setSchemaLoading(false);
      }
    };
    fetchSchema();
  }, [isCustomDataset, activeDataset?.industry, activeDataset?.datasetId]);

  const handleCustomPredict = async (payload, customerId) => {
    if (!activeDataset?.datasetId || !activeDataset?.isTrained) return;
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await axios.post(`/api/datasets/${activeDataset.datasetId}/predict`, payload);
      if (res.data?.status === 'success' && res.data?.result) {
        const predRes = res.data.result;
        setResult(predRes);
        onPredictionSuccess(predRes, customerId || `CUST-${Math.floor(1000 + Math.random() * 9000)}`);
      } else {
        throw new Error(res.data?.message || 'Prediction failed.');
      }
    } catch (err) {
      setErrorMsg(err?.response?.data?.message || err?.message || 'Custom prediction request failed.');
    } finally {
      setLoading(false);
    }
  };

  const handleChange = (e) => {
    const { name, value } = e.target;
    setFormData((prev) => ({
      ...prev,
      [name]: ['Tenure Months', 'Monthly Charges', 'Total Charges'].includes(name)
        ? (value === '' ? '' : parseFloat(value))
        : value,
    }));
  };

  const handleAddonToggle = (addonName) => {
    if (formData['Internet Service'] === 'No') return;
    setFormData((prev) => ({
      ...prev,
      [addonName]: prev[addonName] === 'Yes' ? 'No' : 'Yes',
    }));
  };

  const handleInternetServiceChange = (e) => {
    const value = e.target.value;
    setFormData((prev) => {
      const next = { ...prev, 'Internet Service': value };
      if (value === 'No') {
        INTERNET_ADDONS.forEach((addon) => {
          next[addon] = 'No internet service';
        });
      } else if (prev['Internet Service'] === 'No') {
        INTERNET_ADDONS.forEach((addon) => {
          next[addon] = 'No';
        });
      }
      return next;
    });
  };

  const handlePhoneServiceChange = (e) => {
    const value = e.target.value;
    setFormData((prev) => ({
      ...prev,
      'Phone Service': value,
      'Multiple Lines': value === 'No' ? 'No phone service' : (prev['Multiple Lines'] === 'No phone service' ? 'No' : prev['Multiple Lines']),
    }));
  };

  const getRetentionRecommendations = (isChurn) => {
    if (isChurn) {
      return [
        { icon: FileText, title: 'Offer Annual Contract', desc: 'Provide 15% discount for upgrading from month-to-month to 1-year contract.' },
        { icon: Gift, title: 'Provide Loyalty Discount', desc: 'Apply a loyalty billing credit for the next 6 billing cycles.' },
        { icon: Package, title: 'Bundle Internet Services', desc: 'Offer free streaming or device protection upgrade to increase stickiness.' },
        { icon: Headphones, title: 'Priority Customer Support', desc: 'Flag account for VIP customer care outreach within 48 hours.' },
        { icon: Mail, title: 'Send Retention Email Campaign', desc: 'Trigger automated personalized retention offer email sequence.' },
      ];
    }
    return [
      { icon: Gift, title: 'Upsell Premium Add-ons', desc: 'Customer is stable; offer tech support or security add-on package.' },
      { icon: FileText, title: 'Contract Renewal Incentive', desc: 'Offer early renewal rewards ahead of contract expiration.' },
      { icon: Mail, title: 'Loyalty Appreciation Message', desc: 'Include in periodic customer appreciation newsletter.' },
    ];
  };

  const handlePredict = async (e) => {
    e.preventDefault();
    const tenure = Number(formData['Tenure Months']);
    const monthly = Number(formData['Monthly Charges']);
    const total = Number(formData['Total Charges']);

    if (formData['Tenure Months'] === '' || Number.isNaN(tenure) || tenure < 0 || tenure > 120) {
      setErrorMsg('Tenure Months must be between 0 and 120.');
      return;
    }
    if (formData['Monthly Charges'] === '' || Number.isNaN(monthly) || monthly < 0 || monthly > 1000) {
      setErrorMsg('Monthly Charges must be a valid non-negative number (0 to 1000).');
      return;
    }
    if (formData['Total Charges'] === '' || Number.isNaN(total) || total < 0 || total > 100000) {
      setShowAdvancedDetails(true);
      setErrorMsg('Total Charges (in Advanced Details) must be a valid non-negative number.');
      return;
    }

    setLoading(true);
    setErrorMsg(null);
    try {
      const payload = { ...formData };
      delete payload['Customer ID'];
      const res = await axios.post('/api/predict', payload);
      if (res.data?.status === 'success' && res.data?.result) {
        const predRes = res.data.result;
        setResult(predRes);
        const trimmedId = (formData['Customer ID'] || '').trim();
        onPredictionSuccess(predRes, trimmedId || `CUST-${Math.floor(1000 + Math.random() * 9000)}`);
      } else {
        throw new Error(res.data?.message || 'Prediction response invalid');
      }
    } catch (err) {
      setErrorMsg(err?.response?.data?.message || err?.message || 'Unable to compute churn prediction.');
    } finally {
      setLoading(false);
    }
  };

  const generatePDFReport = () => {
    if (!result) return;
    const doc = new jsPDF();
    const timestamp = new Date().toLocaleString();
    const isChurn = result.prediction === 'Churn';

    doc.setFillColor(37, 99, 235);
    doc.rect(0, 0, 210, 20, 'F');
    doc.setTextColor(255, 255, 255);
    doc.setFontSize(11);
    doc.setFont('helvetica', 'bold');
    doc.text('RetainSense: Customer Churn Prediction & Retention Report', 14, 13);

    doc.setTextColor(30, 41, 59);
    doc.setFontSize(10);
    doc.setFont('helvetica', 'normal');
    doc.text(`Generated: ${timestamp}`, 14, 28);
    doc.text(`Model Used: ${result.model_used || 'Trained Model'} (Inference: ${result.prediction_time || 12} ms)`, 14, 34);

    doc.setDrawColor(226, 232, 240);
    doc.line(14, 38, 196, 38);

    doc.setFontSize(12);
    doc.setFont('helvetica', 'bold');
    doc.text('Customer Input Parameters', 14, 46);

    doc.setFontSize(9);
    doc.setFont('helvetica', 'normal');
    const col1 = [
      `Gender: ${formData.Gender}`,
      `Senior Citizen: ${formData['Senior Citizen']}`,
      `Partner: ${formData.Partner}`,
      `Dependents: ${formData.Dependents}`,
      `Tenure: ${formData['Tenure Months']} months`,
    ];

    const pdfCurCtx = result?.currency_context || result?.currency;
    const col2 = [
      `Contract: ${formData.Contract}`,
      `Internet Service: ${formData['Internet Service'] || 'N/A'}`,
      `Payment Method: ${formData['Payment Method'] || 'N/A'}`,
      `Monthly Charges: ${isInrReady(pdfCurCtx) && result?.monthly_charges != null ? formatPdfINR(result.monthly_charges, pdfCurCtx) : `${formData['Monthly Charges']} (dataset units)`}`,
      `Total Charges (Input): ${formData['Total Charges']} (dataset units)`,
    ];

    col1.forEach((text, yIdx) => doc.text(text, 14, 54 + yIdx * 5));
    col2.forEach((text, yIdx) => doc.text(text, 110, 54 + yIdx * 5));

    doc.line(14, 82, 196, 82);

    doc.setFontSize(12);
    doc.setFont('helvetica', 'bold');
    doc.text('AI Prediction Result & Financial Impact (Scenario Estimate)', 14, 90);

    doc.setFontSize(9.5);
    doc.setFont('helvetica', 'bold');
    doc.text(`Prediction Result: ${isChurn ? 'Likely to Churn' : 'Low Churn Risk'}`, 14, 97);
    doc.text(`Risk Score: ${result.risk_score}% (${result.risk_level})`, 14, 103);
    doc.text(`Probability: ${result.probability}%`, 110, 97);
    doc.text(`Model Confidence: ${result.confidence}%`, 110, 103);

    const pdfMCharges = result?.monthly_charges ?? parseFloat(formData['Monthly Charges']) ?? 0;
    const pdfProb = result?.probability ? parseFloat(result.probability) / 100 : (result?.risk_score ? result.risk_score / 100 : 0);
    const pdfRevRisk = result?.revenue_at_risk ?? (pdfMCharges * pdfProb);
    const pdfAnnRisk = result?.annual_revenue_at_risk ?? (pdfRevRisk * 12);

    doc.setTextColor(37, 99, 235);
    doc.text(
      `Revenue at Risk (Monthly Charges x Probability): ${formatPdfINR(pdfRevRisk, pdfCurCtx)}/mo (${formatPdfINR(pdfAnnRisk, pdfCurCtx)}/yr)`,
      14,
      109
    );
    doc.setTextColor(30, 41, 59);
    doc.line(14, 114, 196, 114);

    doc.setFontSize(12);
    doc.setFont('helvetica', 'bold');
    doc.text('Key Factors (SHAP Attribution)', 14, 120);

    doc.setFontSize(9);
    doc.setFont('helvetica', 'normal');
    const factors = result.shap_features || [];
    factors.forEach((factor, idx) => {
      doc.text(`• ${factor}`, 14, 128 + idx * 5);
    });

    const splitExplanation = doc.splitTextToSize(`Explanation: "${result.explanation}"`, 180);
    doc.text(splitExplanation, 14, 152);

    const recY = 175;
    doc.line(14, recY, 196, recY);
    doc.setFontSize(12);
    doc.setFont('helvetica', 'bold');
    doc.text('Recommended Business Actions', 14, recY + 8);

    doc.setFontSize(9);
    doc.setFont('helvetica', 'normal');
    const recs = getRetentionRecommendations(isChurn);
    recs.forEach((rec, idx) => {
      doc.text(`[+] ${rec.title}: ${rec.desc}`, 14, recY + 16 + idx * 6);
    });

    doc.save(`RetainSense_Churn_Prediction_Report_${result.risk_score}pct.pdf`);
  };

  const isChurn = result?.prediction === 'Churn';
  const displayLabel = result?.displayResult || (isChurn ? 'Likely to Churn' : 'Low Churn Risk');
  const factorsList = result?.shap_features || [];
  const recommendationsList =
    result?.recommendations && result.recommendations.length > 0
      ? result.recommendations.map((rec) => ({
          icon: FileText,
          title: rec.title,
          desc: rec.desc,
        }))
      : getRetentionRecommendations(isChurn);

  const resCurCtx = result?.currency_context ?? result?.currency ?? null;
  const inrOk = isInrReady(resCurCtx);
  const mCharges = result?.monthly_charges ?? parseFloat(formData['Monthly Charges']) ?? 0;
  const pRatio = result?.probability ? parseFloat(result.probability) / 100 : (result?.risk_score ? result.risk_score / 100 : 0);
  const revAtRisk = result?.revenue_at_risk ?? (mCharges * pRatio);
  const annRevAtRisk = result?.annual_revenue_at_risk ?? (revAtRisk * 12);

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      className="max-w-7xl mx-auto space-y-6 pb-12"
    >
      <PageHeader
        eyebrow="Individual Customer Inference"
        title="Customer Churn Prediction & Explainability"
        subtitle="Simulate customer profiles to compute model-predicted churn probability, individual SHAP contributions, INR exposure estimates, and retention actions."
        badges={
          <>
            <StatusBadge variant="info">
              <Database className="w-3 h-3" />
              {isCustomDataset
                ? `${activeDataset.industryName} • ${activeDataset.datasetId}`
                : 'Telecommunications • ibm_telco_default'}
            </StatusBadge>
            <StatusBadge variant="violet">
              <Zap className="w-3 h-3" />
              SHAP Explainability Enabled
            </StatusBadge>
          </>
        }
        actions={
          onNavigate && (
            <>
              <button type="button" onClick={() => onNavigate('customers')} className="rs-btn-secondary">
                <Users className="w-3.5 h-3.5 text-cyan-400" />
                <span>Customer Directory</span>
              </button>
              <button type="button" onClick={() => onNavigate('analysis')} className="rs-btn-secondary">
                <BarChart2 className="w-3.5 h-3.5 text-violet-400" />
                <span>Model Analysis</span>
              </button>
            </>
          )
        }
      />

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* LEFT: CUSTOMER INPUT FORM */}
        <div className="lg:col-span-5 rs-surface rounded-2xl p-5 sm:p-6 self-start">
          {isCustomDataset ? (
            !activeDataset?.isTrained ? (
              <div className="py-8 text-center space-y-3">
                <Database className="w-8 h-8 text-cyan-400 mx-auto" />
                <h3 className="text-sm font-bold text-white font-['Outfit']">Model Not Trained Yet</h3>
                <p className="text-xs text-slate-400">
                  Prediction is disabled until the selected dataset has a trained model.
                </p>
                {onNavigateToSetup && (
                  <button type="button" onClick={onNavigateToSetup} className="rs-btn-primary">
                    Go to Dataset Setup
                  </button>
                )}
              </div>
            ) : schemaLoading || !customSchema ? (
              <StateNotice type="loading" message={`Loading ${activeDataset?.industryName} schema...`} />
            ) : (
              <DynamicForm
                schema={customSchema}
                onSubmit={handleCustomPredict}
                loading={loading}
                errorMsg={errorMsg}
                onClearError={() => setErrorMsg(null)}
              />
            )
          ) : (
            <form onSubmit={handlePredict} className="space-y-5">
              <div className="border-b border-slate-800 pb-3">
                <h2 className="text-base font-bold text-white font-['Outfit']">Customer Prediction Input</h2>
                <p className="text-[11px] text-slate-400 mt-0.5">
                  Start with the key churn drivers below. Additional pipeline fields are organized under Advanced Details.
                </p>
              </div>

              {errorMsg && <StateNotice type="error" message={errorMsg} />}

              {/* 1. CUSTOMER PROFILE */}
              <div className="space-y-2.5">
                <div>
                  <h3 className="text-[11px] font-bold text-cyan-300 uppercase tracking-wider">Customer Profile</h3>
                  <p className="text-[11px] text-slate-500">Optional identifier for tracking this customer in Recent Predictions</p>
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-300 mb-1">Customer ID (Optional)</label>
                  <input
                    type="text"
                    name="Customer ID"
                    placeholder="e.g. CUST-1001"
                    value={formData['Customer ID']}
                    onChange={handleChange}
                    className="rs-input"
                  />
                </div>
              </div>

              {/* 2. CUSTOMER RELATIONSHIP */}
              <div className="space-y-2.5 pt-2 border-t border-slate-800/70">
                <div>
                  <h3 className="text-[11px] font-bold text-cyan-300 uppercase tracking-wider">Customer Relationship</h3>
                  <p className="text-[11px] text-slate-500">Subscription duration and contract commitment</p>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-300 mb-1">Tenure (Months)</label>
                    <input
                      type="number"
                      name="Tenure Months"
                      min="0"
                      max="120"
                      required
                      value={formData['Tenure Months']}
                      onChange={handleChange}
                      className="rs-input"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-300 mb-1">Contract</label>
                    <select name="Contract" value={formData.Contract} onChange={handleChange} className="rs-input">
                      <option value="Month-to-month">Month-to-month</option>
                      <option value="One year">One year</option>
                      <option value="Two year">Two year</option>
                    </select>
                  </div>
                </div>
              </div>

              {/* 3. SERVICES AND BILLING */}
              <div className="space-y-3 pt-2 border-t border-slate-800/70">
                <div>
                  <h3 className="text-[11px] font-bold text-cyan-300 uppercase tracking-wider">Services and Billing</h3>
                  <p className="text-[11px] text-slate-500">Primary plan, support, and billing characteristics</p>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-300 mb-1">Monthly Charges (Dataset Units)</label>
                    <input
                      type="number"
                      name="Monthly Charges"
                      step="0.01"
                      min="0"
                      required
                      value={formData['Monthly Charges']}
                      onChange={handleChange}
                      className="rs-input"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-300 mb-1">Internet Service</label>
                    <select name="Internet Service" value={formData['Internet Service']} onChange={handleInternetServiceChange} className="rs-input">
                      <option value="Fiber optic">Fiber optic</option>
                      <option value="DSL">DSL</option>
                      <option value="No">No</option>
                    </select>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-300 mb-1">Tech Support</label>
                    <select
                      name="Tech Support"
                      value={formData['Tech Support']}
                      disabled={formData['Internet Service'] === 'No'}
                      onChange={handleChange}
                      className="rs-input disabled:opacity-50"
                    >
                      {formData['Internet Service'] === 'No' ? (
                        <option value="No internet service">No internet service</option>
                      ) : (
                        <>
                          <option value="No">No</option>
                          <option value="Yes">Yes</option>
                        </>
                      )}
                    </select>
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-300 mb-1">Online Security</label>
                    <select
                      name="Online Security"
                      value={formData['Online Security']}
                      disabled={formData['Internet Service'] === 'No'}
                      onChange={handleChange}
                      className="rs-input disabled:opacity-50"
                    >
                      {formData['Internet Service'] === 'No' ? (
                        <option value="No internet service">No internet service</option>
                      ) : (
                        <>
                          <option value="No">No</option>
                          <option value="Yes">Yes</option>
                        </>
                      )}
                    </select>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-300 mb-1">Payment Method</label>
                    <select name="Payment Method" value={formData['Payment Method']} onChange={handleChange} className="rs-input">
                      <option value="Electronic check">Electronic check</option>
                      <option value="Mailed check">Mailed check</option>
                      <option value="Bank transfer (automatic)">Bank transfer (automatic)</option>
                      <option value="Credit card (automatic)">Credit card (automatic)</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-300 mb-1">Paperless Billing</label>
                    <select name="Paperless Billing" value={formData['Paperless Billing']} onChange={handleChange} className="rs-input">
                      <option value="Yes">Yes</option>
                      <option value="No">No</option>
                    </select>
                  </div>
                </div>
              </div>

              {/* 4. EXPANDABLE ADVANCED DETAILS */}
              <div className="pt-2 border-t border-slate-800/70">
                <button
                  type="button"
                  onClick={() => setShowAdvancedDetails((prev) => !prev)}
                  className="w-full flex items-center justify-between px-3.5 py-2.5 rounded-xl bg-slate-900/70 border border-slate-800 hover:border-slate-700 text-xs font-semibold text-slate-200 transition-colors cursor-pointer"
                >
                  <span className="flex items-center gap-2">
                    <SlidersHorizontal className="w-3.5 h-3.5 text-cyan-400" />
                    <span>Advanced Details (11 additional model inputs)</span>
                  </span>
                  {showAdvancedDetails ? (
                    <ChevronUp className="w-4 h-4 text-slate-400" />
                  ) : (
                    <ChevronDown className="w-4 h-4 text-slate-400" />
                  )}
                </button>

                {showAdvancedDetails && (
                  <div className="mt-3 p-3.5 rounded-xl rs-surface-muted space-y-4">
                    <p className="text-[11px] text-slate-400">
                      These 11 attributes are also required by the trained Telco model and are pre-populated with valid baseline defaults unless modified.
                    </p>

                    <div>
                      <label className="block text-[11px] font-semibold text-slate-300 mb-1">Total Charges (Dataset Units)</label>
                      <input
                        type="number"
                        name="Total Charges"
                        step="0.01"
                        min="0"
                        required
                        value={formData['Total Charges']}
                        onChange={handleChange}
                        className="rs-input"
                      />
                    </div>

                    <div className="space-y-2">
                      <h4 className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">Demographics</h4>
                      <div className="grid grid-cols-2 gap-3">
                        {[
                          ['Gender', ['Female', 'Male']],
                          ['Senior Citizen', ['No', 'Yes']],
                          ['Partner', ['Yes', 'No']],
                          ['Dependents', ['No', 'Yes']],
                        ].map(([name, opts]) => (
                          <div key={name}>
                            <label className="block text-[11px] font-semibold text-slate-300 mb-1">{name}</label>
                            <select name={name} value={formData[name]} onChange={handleChange} className="rs-input">
                              {opts.map((o) => <option key={o} value={o}>{o}</option>)}
                            </select>
                          </div>
                        ))}
                      </div>
                    </div>

                    <div className="space-y-2">
                      <h4 className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">Phone &amp; Optional Add-Ons</h4>
                      <div className="grid grid-cols-2 gap-3">
                        <div>
                          <label className="block text-[11px] font-semibold text-slate-300 mb-1">Phone Service</label>
                          <select name="Phone Service" value={formData['Phone Service']} onChange={handlePhoneServiceChange} className="rs-input">
                            <option value="Yes">Yes</option>
                            <option value="No">No</option>
                          </select>
                        </div>
                        <div>
                          <label className="block text-[11px] font-semibold text-slate-300 mb-1">Multiple Lines</label>
                          <select
                            name="Multiple Lines"
                            value={formData['Multiple Lines']}
                            disabled={formData['Phone Service'] === 'No'}
                            onChange={handleChange}
                            className="rs-input disabled:opacity-50"
                          >
                            {formData['Phone Service'] === 'No' ? (
                              <option value="No phone service">No phone service</option>
                            ) : (
                              <>
                                <option value="No">No</option>
                                <option value="Yes">Yes</option>
                              </>
                            )}
                          </select>
                        </div>
                      </div>

                      <div>
                        <span className="block text-[11px] font-semibold text-slate-400 mb-1.5">
                          Additional Internet Add-Ons {formData['Internet Service'] === 'No' ? '(Disabled)' : ''}
                        </span>
                        <div className="grid grid-cols-2 gap-2">
                          {INTERNET_ADDONS.filter(
                            (addon) => addon !== 'Tech Support' && addon !== 'Online Security'
                          ).map((addon) => {
                            const active = formData[addon] === 'Yes';
                            const disabled = formData['Internet Service'] === 'No';
                            return (
                              <button
                                key={addon}
                                type="button"
                                disabled={disabled}
                                onClick={() => handleAddonToggle(addon)}
                                className={`px-2.5 py-2 rounded-xl text-[11px] font-semibold border transition-all text-left flex items-center justify-between cursor-pointer ${
                                  disabled
                                    ? 'bg-slate-900/40 text-slate-600 border-slate-800 cursor-not-allowed'
                                    : active
                                    ? 'bg-cyan-500/15 border-cyan-500/40 text-cyan-300'
                                    : 'bg-slate-900/80 border-slate-800 text-slate-300 hover:border-slate-700'
                                }`}
                              >
                                <span className="truncate">{addon}</span>
                                {active && !disabled && <Check className="w-3.5 h-3.5 text-cyan-400 shrink-0" />}
                              </button>
                            );
                          })}
                        </div>
                      </div>
                    </div>
                  </div>
                )}
              </div>

              <button type="submit" disabled={loading} className="rs-btn-primary w-full py-3">
                {loading ? (
                  <>
                    <RefreshCw className="w-4 h-4 animate-spin" />
                    <span>Analyzing Customer Risk...</span>
                  </>
                ) : (
                  <>
                    <Sparkles className="w-4 h-4" />
                    <span>Predict Customer Risk</span>
                  </>
                )}
              </button>
            </form>
          )}
        </div>

        {/* RIGHT: PREDICTION OUTPUT */}
        <div className="lg:col-span-7 space-y-5">
          <AnimatePresence mode="wait">
            {result ? (
              <motion.div
                key="result"
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -12 }}
                className="space-y-5"
              >
                <ChartCard
                  title="Model Prediction Result"
                  subtitle="Statistical churn probability estimate (not a confirmed future outcome)"
                  badge={
                    <StatusBadge variant={isChurn ? 'danger' : 'success'}>
                      {displayLabel}
                    </StatusBadge>
                  }
                  actions={
                    <button type="button" onClick={generatePDFReport} className="rs-btn-secondary py-1.5 px-3">
                      <Download className="w-3.5 h-3.5 text-cyan-400" />
                      <span>Export PDF</span>
                    </button>
                  }
                >
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-center">
                    <div className="p-3 rounded-xl rs-surface-muted">
                      <span className="text-[10px] font-bold uppercase text-slate-400">Risk Score</span>
                      <p className="text-xl font-extrabold text-white font-['Outfit'] mt-0.5">{result.risk_score}%</p>
                    </div>
                    <div className="p-3 rounded-xl rs-surface-muted">
                      <span className="text-[10px] font-bold uppercase text-slate-400">Churn Probability</span>
                      <p className="text-xl font-extrabold text-cyan-300 font-['Outfit'] mt-0.5">{result.probability}%</p>
                    </div>
                    <div className="p-3 rounded-xl rs-surface-muted">
                      <span className="text-[10px] font-bold uppercase text-slate-400">Confidence</span>
                      <p className="text-xl font-extrabold text-slate-200 font-['Outfit'] mt-0.5">{result.confidence}%</p>
                    </div>
                  </div>

                  {result.warnings?.length > 0 && (
                    <StateNotice
                      type="warning"
                      title="Input Consistency Warnings"
                      message={result.warnings.join(' • ')}
                    />
                  )}

                  {/* Scenario Financial Impact (INR Only) */}
                  <div className="p-4 rounded-xl rs-surface-muted flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                    <div className="flex items-center gap-3">
                      <div className="w-10 h-10 rounded-xl bg-cyan-500/15 border border-cyan-500/30 text-cyan-300 flex items-center justify-center shrink-0">
                        <IndianRupee className="w-5 h-5" />
                      </div>
                      <div>
                        <p className="text-xs font-bold text-white">
                          Revenue at Risk (Scenario Estimate • INR)
                        </p>
                        <p className="text-[11px] text-slate-400">
                          {inrOk
                            ? `${formatReportingMoney(mCharges, resCurCtx)} monthly basis × ${result.probability}% probability`
                            : 'Configure an exchange rate on the Dashboard to display INR financial impact.'}
                        </p>
                      </div>
                    </div>
                    <div className="sm:text-right">
                      <p className="text-lg font-extrabold text-cyan-300 font-['Outfit']">
                        {formatReportingMoney(revAtRisk, resCurCtx)} <span className="text-[10px] text-slate-400">/ mo</span>
                      </p>
                      <p className="text-[11px] text-slate-400">
                        {formatReportingMoney(annRevAtRisk, resCurCtx)} / yr impact
                      </p>
                    </div>
                  </div>

                  <RiskMeter
                    score={result.risk_score}
                    riskLevel={result.risk_level}
                    probability={result.probability}
                  />
                </ChartCard>

                {/* Individual SHAP Explanation */}
                <ChartCard
                  title="Individual SHAP Feature Attribution"
                  subtitle="Non-causal feature contributions explaining this customer's predicted score"
                  badge={<StatusBadge variant="violet">{result.model_used || 'Trained Model'}</StatusBadge>}
                >
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                    {factorsList.map((factor, idx) => {
                      const lower = String(factor).toLowerCase();
                      const isRiskIncreasing = lower.includes('+') || lower.includes('increase') || lower.includes('higher');
                      const isRiskReducing = lower.includes('reduce') || lower.includes('lower') || lower.includes('decrease');
                      const dotClass = isRiskIncreasing
                        ? 'bg-rose-400'
                        : isRiskReducing
                        ? 'bg-emerald-400'
                        : 'bg-cyan-400';
                      return (
                        <div key={idx} className="flex items-center gap-2.5 text-xs font-medium text-slate-200 p-2.5 rounded-xl rs-surface-muted">
                          <span className={`w-2 h-2 rounded-full ${dotClass} shrink-0`} />
                          <span>{factor}</span>
                        </div>
                      );
                    })}
                  </div>
                  {result.explanation && <StateNotice type="info" message={result.explanation} />}
                </ChartCard>

                {/* Retention Recommendations + Workflow Links */}
                <ChartCard
                  title="Recommended Business Actions"
                  subtitle="Decision-support suggestions (do not guarantee churn prevention)"
                >
                  <div className="space-y-2.5">
                    {recommendationsList.map((rec, idx) => (
                      <div key={idx} className="p-3 rounded-xl rs-surface-muted flex items-start gap-3">
                        <div className="p-1.5 rounded-lg bg-emerald-500/15 text-emerald-300 mt-0.5">
                          <Check className="w-3.5 h-3.5" />
                        </div>
                        <div>
                          <h4 className="text-xs font-bold text-white">{rec.title}</h4>
                          <p className="text-xs text-slate-400 mt-0.5">{rec.desc}</p>
                        </div>
                      </div>
                    ))}
                  </div>

                  {onNavigate && (
                    <div className="flex flex-wrap gap-2.5 pt-2">
                      <button type="button" onClick={() => onNavigate('customers')} className="rs-btn-secondary">
                        Browse Customers
                      </button>
                      <button type="button" onClick={() => onNavigate('analysis')} className="rs-btn-secondary">
                        Model Analysis
                      </button>
                      <button type="button" onClick={() => onNavigate('dashboard')} className="rs-btn-primary">
                        Campaign Cost-Benefit Analysis
                      </button>
                    </div>
                  )}
                </ChartCard>
              </motion.div>
            ) : (
              <div className="rs-surface rounded-2xl p-12 text-center space-y-3">
                <AlertCircle className="w-10 h-10 text-cyan-400 mx-auto" />
                <h3 className="text-base font-bold text-white font-['Outfit']">Ready for Customer Risk Inference</h3>
                <p className="text-xs text-slate-400 max-w-sm mx-auto">
                  Complete the customer input form and click Predict Customer Risk to compute churn probability, individual SHAP contributions, INR exposure, and retention actions.
                </p>
              </div>
            )}
          </AnimatePresence>
        </div>
      </div>
    </motion.div>
  );
};

export default Prediction;
