import React from 'react';
import {
  Activity,
  BarChart2,
  Database,
  FileSpreadsheet,
  LayoutDashboard,
  LineChart,
  LogOut,
  Target,
  UserCog,
  Users,
  X,
} from 'lucide-react';

export const NAV_ITEMS = [
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard, roles: ['admin', 'analyst', 'manager'] },
  { id: 'customers', label: 'Customers', icon: Users, roles: ['admin', 'manager'] },
  { id: 'analytics', label: 'Analytics', icon: LineChart, roles: ['admin', 'analyst', 'manager'] },
  { id: 'reports', label: 'Reports', icon: FileSpreadsheet, roles: ['admin', 'analyst', 'manager'] },
  { id: 'prediction', label: 'Prediction', icon: Target, roles: ['admin', 'analyst', 'manager'] },
  { id: 'analysis', label: 'Model Analysis', icon: BarChart2, roles: ['admin', 'analyst', 'manager'] },
  { id: 'setup', label: 'Datasets', icon: Database, roles: ['admin', 'analyst'] },
  { id: 'users', label: 'User Management', icon: UserCog, roles: ['admin'] },
];

const Sidebar = ({ activeTab, setActiveTab, activeDataset, mobileOpen, onCloseMobile, authUser, onLogout, loggingOut }) => {
  const handleSelect = (id) => {
    setActiveTab(id);
    if (onCloseMobile) onCloseMobile();
  };

  const navContent = (
    <div className="flex flex-col h-full bg-[#0b111e] border-r border-slate-800/80 w-64">
      {/* Brand */}
      <div className="h-16 shrink-0 px-5 flex items-center justify-between border-b border-slate-800/80">
        <button
          type="button"
          onClick={() => handleSelect('dashboard')}
          className="flex items-center gap-2.5 text-left cursor-pointer"
        >
          <div className="w-9 h-9 rounded-xl rs-accent-gradient text-white flex items-center justify-center shadow-md shadow-cyan-500/20">
            <Activity className="w-5 h-5" />
          </div>
          <div>
            <span className="text-lg font-extrabold text-white font-['Outfit'] tracking-tight">
              Retain<span className="text-cyan-400">Sense</span>
            </span>
            <p className="text-[10px] text-slate-400 font-medium leading-none mt-0.5">
              Retention Intelligence
            </p>
          </div>
        </button>

        {onCloseMobile && (
          <button
            type="button"
            onClick={onCloseMobile}
            aria-label="Close navigation menu"
            className="lg:hidden p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800"
          >
            <X className="w-4 h-4" />
          </button>
        )}
      </div>

      {/* Navigation Links */}
      <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto" aria-label="Primary Sidebar">
        <p className="px-3 pb-2 text-[10px] font-bold uppercase tracking-widest text-slate-500">
          Workspace
        </p>
        {NAV_ITEMS.filter((item) => item.roles.includes(authUser?.role || '')).map((item) => {
          const Icon = item.icon;
          const isActive = activeTab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => handleSelect(item.id)}
              className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition-all cursor-pointer ${
                isActive
                  ? 'bg-cyan-500/12 text-cyan-300 border border-cyan-500/30 font-semibold shadow-xs'
                  : 'text-slate-400 hover:text-slate-100 hover:bg-slate-800/60 border border-transparent'
              }`}
            >
              <Icon className={`w-4 h-4 ${isActive ? 'text-cyan-400' : 'text-slate-500'}`} />
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>

      {/* Active Dataset Footer Card */}
      <div className="p-3.5 border-t border-slate-800/80">
        <div className="p-3 rounded-xl bg-slate-900/90 border border-slate-800 space-y-1.5">
          <p className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
            Active Dataset
          </p>
          <p className="text-xs font-bold text-slate-100 truncate">
            {activeDataset?.industryName || (activeDataset ? 'IBM Telco Customer Churn' : 'No Active Dataset')}
          </p>
          <p className="text-[11px] text-cyan-400 font-mono truncate">
            {activeDataset?.mode === 'custom' && activeDataset?.datasetId
              ? activeDataset.datasetId
              : activeDataset
              ? 'ibm_telco_default'
              : 'Upload a dataset to begin'}
          </p>
          {['admin', 'analyst'].includes(authUser?.role) && (
            <button
              type="button"
              onClick={() => handleSelect('setup')}
              className="mt-1 w-full py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-[11px] font-semibold text-slate-200 transition-colors cursor-pointer"
            >
              Switch / Upload Dataset
            </button>
          )}
        </div>

        {authUser && (
          <div className="mt-3 p-3 rounded-xl bg-slate-900/70 border border-slate-800/90 space-y-2">
            <div className="min-w-0">
              <p className="text-xs font-semibold text-slate-100 truncate">
                {authUser.full_name}
              </p>
              <p className="text-[11px] text-slate-400 truncate">
                {authUser.organization?.name || 'Organization'} • <span className="capitalize text-cyan-300 font-medium">{authUser.role}</span>
              </p>
            </div>
            {onLogout && (
              <button
                type="button"
                onClick={onLogout}
                disabled={loggingOut}
                className="w-full py-1.5 px-2.5 rounded-lg bg-slate-800/90 hover:bg-rose-500/15 hover:text-rose-300 border border-slate-700/70 hover:border-rose-500/40 text-[11px] font-semibold text-slate-300 transition-colors flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-60"
              >
                <LogOut className="w-3.5 h-3.5" />
                <span>{loggingOut ? 'Signing out...' : 'Sign Out'}</span>
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop Fixed Sidebar */}
      <aside className="hidden lg:block shrink-0 h-screen">{navContent}</aside>

      {/* Mobile / Tablet Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div
            className="fixed inset-0 bg-slate-950/75 backdrop-blur-xs"
            onClick={onCloseMobile}
          />
          <div className="relative z-10 h-full">{navContent}</div>
        </div>
      )}
    </>
  );
};

export default Sidebar;
