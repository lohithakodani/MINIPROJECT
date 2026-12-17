import React from 'react';
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, Legend } from 'recharts';

const ModelComparisonChart = ({ data, dark = false }) => {
  if (!data || data.length === 0) {
    return (
      <div className="w-full h-64 flex items-center justify-center text-sm font-medium text-slate-400">
        Model comparison data not available yet.
      </div>
    );
  }

  const chartData = data;

  return (
    <div className="w-full h-64">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          layout="vertical"
          data={chartData}
          margin={{ top: 10, right: 20, left: 30, bottom: 5 }}
        >
          <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke={dark ? '#1e293b' : '#f1f5f9'} />
          <XAxis type="number" domain={[0, 100]} unit="%" stroke="#94a3b8" tick={{ fontSize: 11, fill: dark ? '#94a3b8' : '#64748b' }} />
          <YAxis dataKey="model" type="category" stroke={dark ? '#cbd5e1' : '#475569'} tick={{ fontSize: 12, fontWeight: 500, fill: dark ? '#cbd5e1' : '#475569' }} width={90} />
          <Tooltip
            formatter={(value) => [`${value}%`]}
            contentStyle={
              dark
                ? { backgroundColor: '#0f172a', borderRadius: '12px', border: '1px solid #334155', color: '#f8fafc' }
                : { backgroundColor: '#ffffff', borderRadius: '12px', border: '1px solid #e2e8f0', boxShadow: '0 4px 12px rgba(0,0,0,0.05)' }
            }
          />
          <Legend wrapperStyle={{ paddingTop: '8px', fontSize: '12px', color: dark ? '#cbd5e1' : '#334155' }} />
          <Bar dataKey="accuracy" name="Accuracy" fill={dark ? '#64748b' : '#94a3b8'} radius={[0, 4, 4, 0]} barSize={10} />
          <Bar dataKey="f1_score" name="F1 Score" fill={dark ? '#8b5cf6' : '#fb923c'} radius={[0, 4, 4, 0]} barSize={10} />
          <Bar dataKey="roc_auc" name="ROC-AUC" fill={dark ? '#06b6d4' : '#f97316'} radius={[0, 4, 4, 0]} barSize={10} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
};

export default ModelComparisonChart;
