import React from 'react';
import { AlertCircle, CheckCircle2, Info, Loader2 } from 'lucide-react';

const BADGE_VARIANTS = {
  success: 'bg-emerald-500/10 text-emerald-300 border-emerald-500/30',
  warning: 'bg-amber-500/10 text-amber-300 border-amber-500/30',
  danger: 'bg-rose-500/10 text-rose-300 border-rose-500/30',
  info: 'bg-cyan-500/10 text-cyan-300 border-cyan-500/30',
  violet: 'bg-violet-500/10 text-violet-300 border-violet-500/30',
  neutral: 'bg-slate-800/80 text-slate-300 border-slate-700',
};

export const StatusBadge = ({ variant = 'neutral', children, className = '' }) => (
  <span
    className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-semibold border ${
      BADGE_VARIANTS[variant] || BADGE_VARIANTS.neutral
    } ${className}`}
  >
    {children}
  </span>
);

export const PageHeader = ({ eyebrow, title, subtitle, badges, actions }) => (
  <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4 pb-2">
    <div className="space-y-1">
      {eyebrow && (
        <span className="text-[11px] font-bold uppercase tracking-widest text-cyan-400">
          {eyebrow}
        </span>
      )}
      <h1 className="text-2xl sm:text-3xl font-extrabold text-white font-['Outfit'] tracking-tight">
        {title}
      </h1>
      {subtitle && <p className="text-sm text-slate-400 font-medium max-w-2xl">{subtitle}</p>}
      {badges && <div className="flex flex-wrap items-center gap-2 pt-1.5">{badges}</div>}
    </div>
    {actions && <div className="flex flex-wrap items-center gap-2.5 self-start lg:self-auto">{actions}</div>}
  </div>
);

const KPI_ACCENTS = {
  blue: 'from-blue-500/15 to-blue-600/5 border-blue-500/25 text-blue-400',
  cyan: 'from-cyan-500/15 to-cyan-600/5 border-cyan-500/25 text-cyan-400',
  violet: 'from-violet-500/15 to-violet-600/5 border-violet-500/25 text-violet-400',
  emerald: 'from-emerald-500/15 to-emerald-600/5 border-emerald-500/25 text-emerald-400',
  amber: 'from-amber-500/15 to-amber-600/5 border-amber-500/25 text-amber-400',
  rose: 'from-rose-500/15 to-rose-600/5 border-rose-500/25 text-rose-400',
  slate: 'from-slate-800/70 to-slate-900/60 border-slate-700/70 text-slate-300',
};

export const KpiCard = ({ label, value, subvalue, icon: Icon, accent = 'blue' }) => {
  const accentCls = KPI_ACCENTS[accent] || KPI_ACCENTS.blue;
  return (
    <div className="rs-surface rounded-2xl p-4 sm:p-5 flex flex-col justify-between gap-3">
      <div className="flex items-start justify-between gap-2">
        <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400">{label}</span>
        {Icon && (
          <div className={`w-8 h-8 rounded-xl bg-gradient-to-br border flex items-center justify-center shrink-0 ${accentCls}`}>
            <Icon className="w-4 h-4" />
          </div>
        )}
      </div>
      <div>
        <p className="text-xl sm:text-2xl font-extrabold text-white font-['Outfit'] tracking-tight break-words">
          {value ?? 'N/A'}
        </p>
        {subvalue && <p className="text-xs text-slate-400 mt-1 font-medium">{subvalue}</p>}
      </div>
    </div>
  );
};

export const ChartCard = ({ title, subtitle, badge, actions, children, className = '' }) => (
  <section className={`rs-surface rounded-2xl p-5 sm:p-6 space-y-4 ${className}`}>
    <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 border-b border-slate-800/90 pb-3.5">
      <div>
        <h2 className="text-base sm:text-lg font-bold text-white font-['Outfit']">{title}</h2>
        {subtitle && <p className="text-xs text-slate-400 mt-0.5">{subtitle}</p>}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {badge}
        {actions}
      </div>
    </div>
    {children}
  </section>
);

export const StateNotice = ({ type = 'info', title, message }) => {
  const styles = {
    loading: 'bg-slate-900/90 border-slate-700 text-slate-300',
    error: 'bg-rose-500/10 border-rose-500/30 text-rose-200',
    warning: 'bg-amber-500/10 border-amber-500/30 text-amber-200',
    success: 'bg-emerald-500/10 border-emerald-500/30 text-emerald-200',
    empty: 'bg-slate-900/70 border-slate-800 text-slate-400',
    info: 'bg-cyan-500/10 border-cyan-500/30 text-cyan-200',
  };
  const iconMap = {
    loading: <Loader2 className="w-4 h-4 animate-spin text-cyan-400 shrink-0 mt-0.5" />,
    error: <AlertCircle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />,
    warning: <AlertCircle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />,
    success: <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />,
    empty: <Info className="w-4 h-4 text-slate-400 shrink-0 mt-0.5" />,
    info: <Info className="w-4 h-4 text-cyan-400 shrink-0 mt-0.5" />,
  };

  return (
    <div className={`p-3.5 rounded-xl border text-xs flex items-start gap-2.5 ${styles[type] || styles.info}`}>
      {iconMap[type] || iconMap.info}
      <div>
        {title && <p className="font-bold">{title}</p>}
        {message && <p className={title ? 'mt-0.5 opacity-90' : ''}>{message}</p>}
      </div>
    </div>
  );
};
