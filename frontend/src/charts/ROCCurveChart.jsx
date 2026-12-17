import React from 'react';
import { ResponsiveContainer, LineChart, Line, XAxis, YAxis, Tooltip, CartesianGrid, Legend } from 'recharts';

const ROCCurveChart = ({ rocPoints, auc, modelName = 'Selected Model', dark = false }) => {
  if (!rocPoints || rocPoints.length === 0) {
    return (
      <div className="w-full h-72 flex items-center justify-center text-sm font-medium text-slate-400">
        ROC curve data not available yet.
      </div>
    );
  }

  const aucLabel = auc != null ? ` (AUC = ${auc > 1 ? (auc / 100).toFixed(3) : auc})` : '';

  const chartData = rocPoints.map(p => ({
    fpr: p.fpr,
    tpr: p.tpr,
    baseline: p.fpr
  }));

  return (
    <div className="w-full h-72">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={chartData} margin={{ top: 10, right: 30, left: 10, bottom: 25 }}>
          <CartesianGrid strokeDasharray="3 3" stroke={dark ? '#1e293b' : '#f1f5f9'} />
          <XAxis
            dataKey="fpr"
            type="number"
            domain={[0, 1]}
            stroke="#94a3b8"
            tick={{ fontSize: 11, fill: dark ? '#94a3b8' : '#64748b' }}
            label={{ value: 'False Positive Rate (1 - Specificity)', position: 'insideBottom', offset: -15, fontSize: 11, fill: dark ? '#cbd5e1' : '#475569', fontWeight: 600 }}
          />
          <YAxis
            type="number"
            domain={[0, 1]}
            stroke="#94a3b8"
            tick={{ fontSize: 11, fill: dark ? '#94a3b8' : '#64748b' }}
            label={{ value: 'True Positive Rate (Sensitivity)', angle: -90, position: 'insideLeft', fontSize: 11, fill: dark ? '#cbd5e1' : '#475569', fontWeight: 600 }}
          />
          <Tooltip
            formatter={(value, name) => [value, name !== 'Random Baseline (AUC = 0.500)' ? modelName : 'Random Classifier']}
            contentStyle={
              dark
                ? { backgroundColor: '#0f172a', borderRadius: '12px', border: '1px solid #334155', color: '#f8fafc' }
                : { backgroundColor: '#ffffff', borderRadius: '12px', border: '1px solid #e2e8f0', boxShadow: '0 4px 12px rgba(0,0,0,0.05)' }
            }
          />
          <Legend verticalAlign="top" height={40} wrapperStyle={{ fontSize: '12px', fontWeight: 600, color: dark ? '#cbd5e1' : '#334155' }} />
          <Line
            type="monotone"
            dataKey="tpr"
            name={`${modelName}${aucLabel}`}
            stroke={dark ? '#06b6d4' : '#f97316'}
            strokeWidth={3}
            dot={{ r: 3, fill: dark ? '#06b6d4' : '#f97316' }}
            activeDot={{ r: 6 }}
          />
          <Line
            type="monotone"
            dataKey="baseline"
            name="Random Baseline (AUC = 0.500)"
            stroke={dark ? '#475569' : '#cbd5e1'}
            strokeDasharray="5 5"
            strokeWidth={2}
            dot={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
};

export default ROCCurveChart;
