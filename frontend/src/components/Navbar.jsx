import React from 'react';
import { Menu, Sparkles, Database, LogOut } from 'lucide-react';
import { NAV_ITEMS } from './Sidebar';

const Navbar = ({ activeTab, setActiveTab, activeDataset, onOpenMobileMenu, authUser, onLogout, loggingOut }) => {
  const current = NAV_ITEMS.find((item) => item.id === activeTab) || NAV_ITEMS[0];

  return (
    <header className="sticky top-0 z-40 shrink-0 h-16 bg-[#0b111e]/90 backdrop-blur-md border-b border-slate-800/80">
      <div className="h-full max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 flex items-center justify-between gap-4">
        {/* Left: Mobile Menu Toggle + Active Section */}
        <div className="flex items-center gap-3 min-w-0">
          {onOpenMobileMenu && (
            <button
              type="button"
              onClick={onOpenMobileMenu}
              aria-label="Open navigation menu"
              className="lg:hidden p-2 rounded-xl bg-slate-900 border border-slate-800 text-slate-300 hover:text-white cursor-pointer"
            >
              <Menu className="w-5 h-5" />
            </button>
          )}
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <span className="text-sm sm:text-base font-bold text-white font-['Outfit'] truncate">
                {current.label}
              </span>
              <span className="hidden sm:inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-cyan-500/10 text-cyan-300 border border-cyan-500/30">
                <Database className="w-3 h-3" />
                {activeDataset?.mode === 'custom'
                  ? `${activeDataset.industryName} (${activeDataset.datasetId})`
                  : activeDataset
                  ? 'Telecommunications • IBM Telco'
                  : 'No Active Dataset'}
              </span>
            </div>
          </div>
        </div>

        {/* Right: Quick Action Pills + Account / Logout */}
        <div className="flex items-center gap-2.5 shrink-0">
          <span className="hidden md:inline-flex items-center px-2.5 py-1 rounded-lg bg-slate-900 border border-slate-800 text-[11px] font-semibold text-slate-300">
            Reporting: INR (₹)
          </span>
          <button
            type="button"
            onClick={() => setActiveTab('prediction')}
            className="rs-btn-primary"
          >
            <Sparkles className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">Predict Customer</span>
            <span className="sm:hidden">Predict</span>
          </button>
          {authUser && (
            <span className="hidden xl:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-900 border border-slate-800 text-[11px] font-medium text-slate-300">
              <span className="text-slate-100 font-semibold">{authUser.full_name}</span>
              <span className="text-slate-600">•</span>
              <span className="text-slate-300 truncate max-w-[140px]">{authUser.organization?.name || 'Org'}</span>
              <span className="text-slate-600">•</span>
              <span className="capitalize text-cyan-300 font-semibold">{authUser.role}</span>
            </span>
          )}
          {authUser && onLogout && (
            <button
              type="button"
              onClick={onLogout}
              disabled={loggingOut}
              title={`Sign out (${authUser.email})`}
              className="rs-btn-secondary py-2 px-3 text-xs disabled:opacity-60"
            >
              <LogOut className="w-3.5 h-3.5 text-slate-400" />
              <span className="hidden sm:inline">{loggingOut ? 'Signing out...' : 'Logout'}</span>
            </button>
          )}
        </div>
      </div>
    </header>
  );
};

export default Navbar;
