import React, { useEffect, useState } from 'react';
import axios from 'axios';
import jsPDF from 'jspdf';
import { motion } from 'framer-motion';
import {
  Database,
  Download,
  FileSpreadsheet,
  FileText,
  IndianRupee,
  Layers,
  Loader2,
} from 'lucide-react';
import {
  ChartCard,
  KpiCard,
  PageHeader,
  StateNotice,
  StatusBadge,
} from '../components/ui/DesignSystem';
import { isInrReady } from '../utils/currency';

const REPORT_OPTIONS = [
  { id: 'customer_data', label: 'A. Customer Data Report' },
  { id: 'model_performance', label: 'B. Model Performance Report' },
  { id: 'retention_analytics', label: 'C. Customer Retention Analytics' },
  { id: 'financial_impact', label: 'D. Financial Impact Report' },
];

const toPdfSafeText = (val) => {
  if (val == null) return 'N/A';
  // Replace ₹ with "INR " for jsPDF built-in Helvetica compatibility; never emit '$'
  return String(val).replace(/₹/g, 'INR ');
};

const Reports = ({ activeDataset, onSelectDataset }) => {
  const [datasetsList, setDatasetsList] = useState([]);
  const [industryFilter, setIndustryFilter] = useState('ALL');
  const [reportType, setReportType] = useState('financial_impact');
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [downloadingCsv, setDownloadingCsv] = useState(false);
  const [exportSuccess, setExportSuccess] = useState(null);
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
        // graceful fallback
      }
    };
    fetchDatasets();
  }, [activeDataset?.datasetId]);

  useEffect(() => {
    const fetchReport = async () => {
      setLoading(true);
      setError(null);
      setExportSuccess(null);
      try {
        const url =
          activeDataset?.mode === 'custom' && activeDataset?.datasetId
            ? `/api/datasets/${activeDataset.datasetId}/reports/${reportType}`
            : `/api/reports/${reportType}`;
        const res = await axios.get(url);
        if (res.data?.status !== 'success') {
          throw new Error(res.data?.message || 'Failed to load report.');
        }
        setReport(res.data.report);
      } catch (err) {
        setReport(null);
        setError(err?.response?.data?.message || err?.message || 'Unable to generate report.');
      } finally {
        setLoading(false);
      }
    };
    fetchReport();
  }, [activeDataset?.datasetId, activeDataset?.mode, reportType]);

  const handleDatasetChange = (e) => {
    const found = datasetsList.find((d) => d.dataset_id === e.target.value);
    if (found && onSelectDataset) onSelectDataset(found);
  };

  const handleDownloadCsv = async () => {
    setDownloadingCsv(true);
    setError(null);
    setExportSuccess(null);
    try {
      const url =
        activeDataset?.mode === 'custom' && activeDataset?.datasetId
          ? `/api/datasets/${activeDataset.datasetId}/reports/${reportType}/csv`
          : `/api/reports/${reportType}/csv`;
      const res = await axios.get(url, { responseType: 'blob' });
      const blob = new Blob([res.data], { type: 'text/csv;charset=utf-8;' });
      const fileName = `RetainSense_${reportType}_${selectedDatasetId}.csv`;
      const link = document.createElement('a');
      link.href = URL.createObjectURL(blob);
      link.download = fileName;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(link.href);
      setExportSuccess(`CSV downloaded: ${fileName}`);
    } catch (err) {
      setError(err?.response?.data?.message || err?.message || 'CSV download failed.');
    } finally {
      setDownloadingCsv(false);
    }
  };

  const handleDownloadPdf = () => {
    if (!report) return;
    setError(null);
    setExportSuccess(null);
    try {
      const doc = new jsPDF();
      let y = 14;

      const ensureSpace = (needed = 12) => {
        if (y + needed > 282) {
          doc.addPage();
          y = 16;
        }
      };

      doc.setFillColor(37, 99, 235);
      doc.rect(0, 0, 210, 20, 'F');
      doc.setTextColor(255, 255, 255);
      doc.setFontSize(12);
      doc.setFont('helvetica', 'bold');
      doc.text('RetainSense: Churn Prediction & Retention Intelligence Report', 14, 13);

      y = 28;
      doc.setTextColor(30, 41, 59);
      doc.setFontSize(14);
      doc.text(toPdfSafeText(report.report_title), 14, y);
      y += 7;

      doc.setFontSize(9.5);
      doc.setFont('helvetica', 'normal');
      doc.text(`Generated: ${toPdfSafeText(report.generated_at)}`, 14, y);
      doc.text(`Industry: ${toPdfSafeText(report.industry)}  |  Dataset: ${toPdfSafeText(report.dataset_id)}`, 110, y);
      y += 5;
      doc.text(`Reporting Currency: ${report.inr_ready ? 'INR' : 'INR Conversion Unavailable'}  |  Records: ${report.total_records}`, 14, y);
      y += 6;

      doc.setDrawColor(226, 232, 240);
      doc.line(14, y, 196, y);
      y += 6;

      const summaryLines = doc.splitTextToSize(toPdfSafeText(report.summary), 182);
      doc.text(summaryLines, 14, y);
      y += summaryLines.length * 5 + 4;

      if (report.kpis?.length > 0) {
        ensureSpace(16);
        doc.setFont('helvetica', 'bold');
        doc.setFontSize(11);
        doc.text('Key Performance Indicators', 14, y);
        y += 6;
        doc.setFont('helvetica', 'normal');
        doc.setFontSize(9.5);
        report.kpis.forEach((kpi) => {
          ensureSpace(7);
          const tag = kpi.type === 'observed' ? '[Observed]' : kpi.type === 'estimate' ? '[Scenario Estimate]' : '[Model]';
          doc.text(`• ${toPdfSafeText(kpi.label)} ${tag}: ${toPdfSafeText(kpi.value)}`, 16, y);
          y += 5.5;
        });
        y += 4;
      }

      (report.tables || []).forEach((tbl) => {
        ensureSpace(18);
        doc.setFont('helvetica', 'bold');
        doc.setFontSize(11);
        doc.text(toPdfSafeText(tbl.title), 14, y);
        y += 6;

        doc.setFontSize(8.5);
        const headersLine = (tbl.headers || []).map(toPdfSafeText).join(' | ');
        const headerWrapped = doc.splitTextToSize(headersLine, 182);
        doc.text(headerWrapped, 14, y);
        y += headerWrapped.length * 4.5 + 1;

        doc.setFont('helvetica', 'normal');
        const maxPdfRows = 60;
        (tbl.rows || []).slice(0, maxPdfRows).forEach((row) => {
          const line = row.map(toPdfSafeText).join(' | ');
          const wrapped = doc.splitTextToSize(line, 182);
          ensureSpace(wrapped.length * 4.5 + 2);
          doc.text(wrapped, 14, y);
          y += wrapped.length * 4.5 + 1;
        });
        if ((tbl.rows || []).length > maxPdfRows) {
          ensureSpace(8);
          const totalNote =
            report.report_type === 'customer_data' && report.total_records > maxPdfRows
              ? `Showing first ${maxPdfRows} of ${report.total_records} total records; download CSV for the full export.`
              : `Showing first ${maxPdfRows} of ${tbl.rows.length} rows; download CSV for the full export.`;
          doc.text(totalNote, 14, y);
          y += 6;
        }
        y += 4;
      });

      if (report.assumptions_and_limitations?.length > 0) {
        ensureSpace(16);
        doc.setFont('helvetica', 'bold');
        doc.setFontSize(11);
        doc.text('Financial Assumptions & Limitations', 14, y);
        y += 6;
        doc.setFont('helvetica', 'normal');
        doc.setFontSize(9);
        report.assumptions_and_limitations.forEach((note) => {
          const wrapped = doc.splitTextToSize(`• ${toPdfSafeText(note)}`, 180);
          ensureSpace(wrapped.length * 4.5 + 2);
          doc.text(wrapped, 14, y);
          y += wrapped.length * 4.5 + 1;
        });
      }

      const fileName = `RetainSense_${report.report_type}_${report.dataset_id}.pdf`;
      doc.save(fileName);
      setExportSuccess(`PDF downloaded: ${fileName}`);
    } catch (err) {
      setError(err?.message || 'PDF export failed.');
    }
  };

  const filteredDatasets =
    industryFilter === 'ALL'
      ? datasetsList
      : datasetsList.filter((d) => d.industry === industryFilter);
  const uniqueIndustries = Array.from(new Set(datasetsList.map((d) => d.industry))).filter(Boolean);
  const inrReady = report?.inr_ready || isInrReady(report?.currency_context || report?.currency);

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      className="space-y-6 pb-12 max-w-7xl mx-auto"
    >
      <PageHeader
        eyebrow="Decision-Support Exports"
        title="CSV & PDF Reports Workspace"
        subtitle="Generate dataset-isolated customer, model performance, retention analytics, and INR financial impact reports."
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
              {inrReady ? 'Reporting: INR (₹)' : 'INR Conversion Unavailable'}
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
                aria-label="Filter reports by industry"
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
              aria-label="Select dataset for report"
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

      {/* Report Type Selector & Export Controls */}
      <div className="rs-surface rounded-2xl p-4 sm:p-5 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div className="flex flex-wrap gap-2">
          {REPORT_OPTIONS.map((opt) => (
            <button
              key={opt.id}
              type="button"
              onClick={() => setReportType(opt.id)}
              className={`px-3.5 py-2 rounded-xl text-xs font-semibold transition-all cursor-pointer ${
                reportType === opt.id
                  ? 'bg-cyan-500/15 text-cyan-300 border border-cyan-500/40'
                  : 'bg-slate-900/80 text-slate-400 border border-slate-800 hover:text-slate-200'
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={handleDownloadCsv}
            disabled={loading || !report || downloadingCsv}
            className="rs-btn-secondary"
          >
            {downloadingCsv ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <FileSpreadsheet className="w-3.5 h-3.5 text-emerald-400" />}
            <span>{downloadingCsv ? 'Exporting CSV...' : 'Download CSV'}</span>
          </button>
          <button
            type="button"
            onClick={handleDownloadPdf}
            disabled={loading || !report}
            className="rs-btn-primary"
          >
            <Download className="w-3.5 h-3.5" />
            <span>Download PDF</span>
          </button>
        </div>
      </div>

      {exportSuccess && <StateNotice type="success" message={exportSuccess} />}
      {loading && (
        <StateNotice
          type="loading"
          title="Preparing Report"
          message={`Generating ${reportType} report preview for ${selectedDatasetId}...`}
        />
      )}
      {!loading && error && <StateNotice type="error" title="Report Unavailable" message={error} />}

      {!loading && !error && report && (
        <ChartCard
          title={report.report_title}
          subtitle={report.summary}
          badge={
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge variant="neutral">
                <FileText className="w-3 h-3" />
                {report.total_records?.toLocaleString()} Records
              </StatusBadge>
              <StatusBadge variant="info">{report.generated_at}</StatusBadge>
            </div>
          }
        >
          {report.report_type === 'customer_data' && report.total_records > 60 && (
            <StateNotice
              type="info"
              message={`Preview displays up to 100 rows and PDF exports include the first 60 of ${report.total_records.toLocaleString()} total records. Use Download CSV for the full dataset export.`}
            />
          )}

          {report.kpis?.length > 0 && (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              {report.kpis.map((kpi) => (
                <KpiCard
                  key={kpi.label}
                  label={kpi.label}
                  value={String(kpi.value)}
                  subvalue={
                    kpi.type === 'observed'
                      ? 'Observed Actual'
                      : kpi.type === 'estimate'
                      ? 'Scenario Estimate'
                      : 'Model Output'
                  }
                  accent={kpi.type === 'observed' ? 'blue' : kpi.type === 'estimate' ? 'cyan' : 'violet'}
                />
              ))}
            </div>
          )}

          {(report.tables || []).map((tbl) => (
            <div key={tbl.title} className="space-y-2.5">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300">{tbl.title}</h3>
              {tbl.rows?.length > 0 ? (
                <div className="overflow-x-auto rounded-xl border border-slate-800 max-h-96">
                  <table className="w-full text-left text-xs">
                    <thead className="sticky top-0 bg-slate-900 border-b border-slate-800">
                      <tr className="text-slate-400 font-semibold uppercase text-[10px]">
                        {(tbl.headers || []).map((h) => (
                          <th key={h} className="py-2.5 px-3 whitespace-nowrap">{h}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {tbl.rows.slice(0, 100).map((row, rIdx) => (
                        <tr key={rIdx} className="hover:bg-slate-800/40">
                          {row.map((cell, cIdx) => (
                            <td key={cIdx} className="py-2 px-3 text-slate-200 whitespace-nowrap">
                              {String(cell)}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <StateNotice type="empty" message="No records available for this section." />
              )}
            </div>
          ))}

          {report.assumptions_and_limitations?.length > 0 && (
            <div className="p-4 rounded-xl rs-surface-muted text-[11px] text-slate-300 space-y-1">
              <p className="font-bold text-white">Assumptions &amp; Limitations</p>
              {report.assumptions_and_limitations.map((note, idx) => (
                <p key={idx}>• {note}</p>
              ))}
            </div>
          )}
        </ChartCard>
      )}
    </motion.div>
  );
};

export default Reports;
