import React from 'react';
import { Radio, Car, ShoppingBag, Repeat, CheckCircle2, Loader2 } from 'lucide-react';
import { StateNotice, StatusBadge } from './ui/DesignSystem';

const INDUSTRY_META = {
  telco: {
    icon: Radio,
    description: 'Telecom subscribers, contract terms, service add-ons, and monthly billing.',
  },
  ride_hailing: {
    icon: Car,
    description: 'Rider trip frequency, cancellations, fares, ratings, and inactivity patterns.',
  },
  ecommerce: {
    icon: ShoppingBag,
    description: 'Order recency, purchase frequency, spend, returns, and cart abandonment.',
  },
  subscription: {
    icon: Repeat,
    description: 'OTT & SaaS plans, billing cycles, usage frequency, failed payments, and status.',
  },
};

const IndustrySelector = ({
  industries,
  loading,
  error,
  selectedIndustry,
  onSelectIndustry,
  schemaLoading,
}) => {
  if (loading) {
    return (
      <div className="rs-surface p-8 flex items-center justify-center space-x-3 text-slate-400 text-sm font-medium">
        <Loader2 className="w-5 h-5 animate-spin text-sky-400" />
        <span>Loading supported industries from backend...</span>
      </div>
    );
  }

  if (error) {
    return (
      <StateNotice
        tone="danger"
        title="Unable to Load Industries"
        message={error}
      />
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-slate-100">
            1. Select Target Industry
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Each industry uses its own schema, churn rules, feature engineering, and isolated ML model.
          </p>
        </div>
        {schemaLoading && (
          <StatusBadge tone="info">
            <Loader2 className="w-3 h-3 animate-spin mr-1" />
            Loading schema...
          </StatusBadge>
        )}
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {industries.map((ind) => {
          const meta = INDUSTRY_META[ind.industry_id] || {
            icon: Radio,
            description: 'Industry-specific churn prediction pipeline.',
          };
          const Icon = meta.icon;
          const isSelected = selectedIndustry === ind.industry_id;

          return (
            <button
              key={ind.industry_id}
              type="button"
              onClick={() => onSelectIndustry(ind.industry_id)}
              className={`text-left p-5 rounded-2xl border transition-all duration-200 flex flex-col justify-between space-y-3 ${
                isSelected
                  ? 'bg-sky-500/10 border-sky-500/50 shadow-lg shadow-sky-950/30 ring-1 ring-sky-500/30'
                  : 'bg-[#0d1627] border-slate-800 hover:border-slate-700 hover:bg-slate-900/70'
              }`}
            >
              <div className="flex items-start justify-between">
                <div
                  className={`w-10 h-10 rounded-xl flex items-center justify-center border ${
                    isSelected
                      ? 'bg-sky-500/20 border-sky-500/40 text-sky-300'
                      : 'bg-slate-900/80 border-slate-800 text-slate-400'
                  }`}
                >
                  <Icon className="w-5 h-5" />
                </div>
                {isSelected && (
                  <CheckCircle2 className="w-5 h-5 text-sky-400" />
                )}
              </div>

              <div>
                <h3 className="text-sm font-semibold text-slate-100">
                  {ind.display_name}
                </h3>
                <p className="text-xs text-slate-400 mt-1 leading-relaxed">
                  {meta.description}
                </p>
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
};

export default IndustrySelector;
