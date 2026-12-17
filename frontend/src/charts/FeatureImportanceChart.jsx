import React from 'react';
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, Cell } from 'recharts';

const FeatureImportanceChart = ({ features, dark = false }) => {
  if (!features || features.length === 0) {
    return (
      <div className="w-full h-72 flex items-center justify-center text-sm font-medium text-slate-400">
        Feature importance data not available yet.
      </div>
    );
  }

  const rawData = features.slice(0, 8);

  const chartData = rawData.map(item => ({
    name: item.feature.replace(/_/g, ' ').replace('Flag', '').trim(),
    score: item.score || Math.round(item.importance * 100)
  })).reverse();

  return (
    <div className="w-full h-72">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          layout="vertical"
          data={chartData}
          margin={{ top: 10, right: 30, left: 10, bottom: 10 }}
        >
          <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke={dark ? '#1e293b' : '#f1f5f9'} />
          <XAxis type="number" stroke={dark ? '#94a3b8' : '#94a3b8'} tick={{ fontSize: 11, fill: dark ? '#94a3b8' : '#64748b' }} />
          <YAxis
            dataKey="name"
            type="category"
            stroke={dark ? '#cbd5e1' : '#475569'}
            tick={{ fontSize: 11, fontWeight: 500, fill: dark ? '#cbd5e1' : '#475569' }}
            width={160}
          />
          <Tooltip
            formatter={(value) => [`${value} idx`, 'SHAP Score']}
            contentStyle={
              dark
                ? { backgroundColor: '#0f172a', borderRadius: '12px', border: '1px solid #334155', color: '#f8fafc' }
                : { backgroundColor: '#ffffff', borderRadius: '12px', border: '1px solid #e2e8f0', boxShadow: '0 4px 12px rgba(0,0,0,0.05)' }
            }
          />
          <Bar dataKey="score" radius={[0, 6, 6, 0]} barSize={14}>
            {chartData.map((entry, index) => (
              <Cell
                key={`cell-${index}`}
                fill={
                  dark
                    ? `rgba(6, 182, 212, ${0.45 + (index / chartData.length) * 0.55})`
                    : `rgba(249, 115, 22, ${0.45 + (index / chartData.length) * 0.55})`
                }
              />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
};

export default FeatureImportanceChart;
