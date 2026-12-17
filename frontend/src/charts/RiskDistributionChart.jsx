import React from 'react';
import { ResponsiveContainer, PieChart, Pie, Cell, Tooltip, Legend } from 'recharts';

const RiskDistributionChart = ({ counts, dark = false }) => {
  if (!counts) {
    return (
      <div className="w-full h-64 flex items-center justify-center text-sm font-medium text-slate-400">
        Risk distribution data not available yet.
      </div>
    );
  }

  const data = [
    { name: 'High Risk', value: counts['High'] ?? counts['High Risk'] ?? 0, color: '#ef4444' },
    { name: 'Medium Risk', value: counts['Medium'] ?? counts['Medium Risk'] ?? 0, color: '#f97316' },
    { name: 'Low Risk', value: counts['Low'] ?? counts['Low Risk'] ?? 0, color: '#eab308' },
    { name: 'Very Low Risk', value: counts['Very Low'] ?? counts['Safe'] ?? 0, color: '#22c55e' },
  ];

  return (
    <div className="w-full h-64 flex items-center justify-center">
      <ResponsiveContainer width="100%" height="100%">
        <PieChart>
          <Pie
            data={data}
            cx="50%"
            cy="45%"
            innerRadius={45}
            outerRadius={75}
            paddingAngle={4}
            dataKey="value"
          >
            {data.map((entry, index) => (
              <Cell
                key={`cell-${index}`}
                fill={entry.color}
                stroke={dark ? '#0f1623' : '#ffffff'}
                strokeWidth={2}
              />
            ))}
          </Pie>
          <Tooltip
            formatter={(value) => [value.toLocaleString(), 'Customers']}
            contentStyle={
              dark
                ? { backgroundColor: '#0f172a', borderRadius: '12px', border: '1px solid #334155', color: '#f8fafc' }
                : { backgroundColor: '#ffffff', borderRadius: '12px', border: '1px solid #e2e8f0', boxShadow: '0 4px 12px rgba(0,0,0,0.05)' }
            }
          />
          <Legend
            verticalAlign="bottom"
            height={36}
            iconType="circle"
            wrapperStyle={{ fontSize: '12px', color: dark ? '#cbd5e1' : '#334155' }}
          />
        </PieChart>
      </ResponsiveContainer>
    </div>
  );
};

export default RiskDistributionChart;
