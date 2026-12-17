import React, { useState, useEffect } from 'react';
import axios from 'axios';
import { ensureCsrfToken, setCsrfToken } from './utils/authClient';
import Navbar from './components/Navbar';
import Sidebar, { NAV_ITEMS } from './components/Sidebar';
import Dashboard from './pages/Dashboard';
import Customers from './pages/Customers';
import Analytics from './pages/Analytics';
import Reports from './pages/Reports';
import Prediction from './pages/Prediction';
import ModelAnalysis from './pages/ModelAnalysis';
import DatasetSetup from './pages/DatasetSetup';
import UserManagement from './pages/UserManagement';
import Login from './pages/Login';
import RegisterCompany from './pages/RegisterCompany';
import { CheckCircle2, Loader2, X } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';

const STORAGE_KEY_DATASET = 'retainsense_active_dataset';
const STORAGE_KEY_TAB = 'retainsense_active_tab';

const DEFAULT_TELCO_DATASET = {
  mode: 'default_telco',
  industry: 'telco',
  industryName: 'IBM Telco Customer Churn',
  datasetId: null,
  filename: 'Telco_customer_churn.xlsx',
  isTrained: true,
};

function App() {
  const [activeTab, setActiveTab] = useState(() => {
    try {
      const savedTab = localStorage.getItem(STORAGE_KEY_TAB);
      return ['dashboard', 'customers', 'analytics', 'reports', 'prediction', 'analysis', 'setup', 'users'].includes(savedTab) ? savedTab : 'dashboard';
    } catch {
      return 'dashboard';
    }
  });
  const [activeDataset, setActiveDataset] = useState(DEFAULT_TELCO_DATASET);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [authUser, setAuthUser] = useState(null);
  const [authChecking, setAuthChecking] = useState(true);
  const [authView, setAuthView] = useState('login');
  const [loggingOut, setLoggingOut] = useState(false);
  const [sessionChecked, setSessionChecked] = useState(false);
  const [dashboardData, setDashboardData] = useState(null);
  const [modelAnalysisData, setModelAnalysisData] = useState(null);
  const [loading, setLoading] = useState(true);

  // Active prediction state (null = dataset average overview)
  const [activePrediction, setActivePrediction] = useState(null);
  const [recentPredictions, setRecentPredictions] = useState([]);

  // Toast notification message
  const [toastMessage, setToastMessage] = useState(null);

  const showToast = (msg) => {
    setToastMessage(msg);
    setTimeout(() => {
      setToastMessage(null);
    }, 4000);
  };

  const fetchAllData = async (datasetCtx = activeDataset) => {
    if (!datasetCtx) {
      setDashboardData(null);
      setModelAnalysisData(null);
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const dashUrl =
        datasetCtx?.mode === 'custom' && datasetCtx?.datasetId
          ? `/api/datasets/${datasetCtx.datasetId}/dashboard`
          : '/api/dashboard';
      const analUrl =
        datasetCtx?.mode === 'custom' && datasetCtx?.datasetId
          ? `/api/datasets/${datasetCtx.datasetId}/model-analysis`
          : '/api/model-analysis';

      const [dashRes, analRes] = await Promise.allSettled([
        axios.get(dashUrl),
        axios.get(analUrl)
      ]);

      if (dashRes.status === 'fulfilled' && dashRes.value.data?.status === 'success') {
        setDashboardData(dashRes.value.data);
        if (dashRes.value.data.recent_predictions && dashRes.value.data.recent_predictions.length > 0) {
          setRecentPredictions(dashRes.value.data.recent_predictions);
        } else if (datasetCtx?.mode === 'custom') {
          setRecentPredictions([]);
        }
      } else {
        setDashboardData(null);
      }

      if (analRes.status === 'fulfilled' && analRes.value.data?.status === 'success') {
        setModelAnalysisData(analRes.value.data);
      } else {
        setModelAnalysisData(null);
      }
    } catch (err) {
      console.error('Error loading API endpoints:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY_TAB, activeTab);
    } catch {
      // Ignore storage write errors
    }
  }, [activeTab]);

  // Resolve organization-scoped datasets and restore persisted selection after authentication
  useEffect(() => {
    if (!authUser) {
      setSessionChecked(false);
      return;
    }
    const resolveOrgDatasets = async () => {
      setSessionChecked(false);
      try {
        const listRes = await axios.get('/api/datasets');
        const orgDatasets = listRes.data?.datasets || [];

        let resolved = null;
        try {
          const raw = localStorage.getItem(STORAGE_KEY_DATASET);
          if (raw) {
            const saved = JSON.parse(raw);
            if (saved?.mode === 'custom' && saved?.datasetId) {
              const matchInOrg = orgDatasets.find((d) => d.dataset_id === saved.datasetId);
              if (matchInOrg) {
                const res = await axios.get(`/api/datasets/${saved.datasetId}`);
                const meta = res.data?.metadata;
                if (
                  res.data?.status === 'success' &&
                  meta &&
                  meta.industry === saved.industry &&
                  meta.training_status === 'trained'
                ) {
                  resolved = {
                    mode: 'custom',
                    industry: meta.industry,
                    industryName: saved.industryName || matchInOrg.industry_name || meta.industry,
                    datasetId: meta.dataset_id,
                    isTrained: true,
                  };
                }
              }
              if (!resolved) {
                localStorage.removeItem(STORAGE_KEY_DATASET);
              }
            }
          }
        } catch {
          try {
            localStorage.removeItem(STORAGE_KEY_DATASET);
          } catch {
            // ignore
          }
        }

        if (!resolved) {
          const defaultTelco = orgDatasets.find((d) => d.dataset_id === 'ibm_telco_default');
          if (defaultTelco) {
            resolved = DEFAULT_TELCO_DATASET;
          } else if (orgDatasets.length > 0) {
            const firstDs = orgDatasets[0];
            resolved = {
              mode: 'custom',
              industry: firstDs.industry,
              industryName: firstDs.industry_name || firstDs.industry,
              datasetId: firstDs.dataset_id,
              isTrained: true,
            };
          } else {
            resolved = null;
          }
        }
        setActiveDataset(resolved);
      } catch {
        setActiveDataset(null);
      } finally {
        setSessionChecked(true);
      }
    };
    resolveOrgDatasets();
  }, [authUser]);

  // Restore authenticated session via HttpOnly cookie (/api/auth/me)
  useEffect(() => {
    const checkAuthSession = async () => {
      try {
        const res = await axios.get('/api/auth/me');
        if (res.data?.csrf_token) {
          setCsrfToken(res.data.csrf_token);
        }
        if (res.data?.authenticated && res.data?.user) {
          setAuthUser(res.data.user);
        } else {
          setAuthUser(null);
        }
      } catch (err) {
        const csrf = err?.response?.data?.csrf_token;
        if (csrf) setCsrfToken(csrf);
        setAuthUser(null);
      } finally {
        setAuthChecking(false);
      }
    };
    checkAuthSession();
  }, []);

  useEffect(() => {
    if (!sessionChecked || !authUser) return;
    fetchAllData(activeDataset);
  }, [activeDataset, sessionChecked, authUser]);

  useEffect(() => {
    if (!authUser) return;
    const allowedTabs = NAV_ITEMS.filter((item) => item.roles.includes(authUser.role)).map((item) => item.id);
    if (!allowedTabs.includes(activeTab)) {
      setActiveTab('dashboard');
    }
  }, [authUser, activeTab]);

  const handleAuthSuccess = (user) => {
    setAuthUser(user);
    setActiveTab('dashboard');
    showToast(`Signed in as ${user.full_name}`);
  };

  const handleLogout = async () => {
    setLoggingOut(true);
    try {
      await ensureCsrfToken();
      const res = await axios.post('/api/auth/logout');
      if (res.data?.csrf_token) {
        setCsrfToken(res.data.csrf_token);
      }
    } catch {
      // Clear client view even if session already expired
    } finally {
      try {
        localStorage.removeItem(STORAGE_KEY_DATASET);
      } catch {
        // ignore
      }
      setLoggingOut(false);
      setAuthUser(null);
      setActiveDataset(null);
      setDashboardData(null);
      setModelAnalysisData(null);
      setActivePrediction(null);
      setRecentPredictions([]);
      setMobileMenuOpen(false);
      setAuthView('login');
    }
  };

  const handleDatasetTrained = (newDatasetCtx) => {
    setActivePrediction(null);
    setRecentPredictions([]);
    const safePersist = {
      mode: 'custom',
      industry: newDatasetCtx.industry,
      industryName: newDatasetCtx.industryName,
      datasetId: newDatasetCtx.datasetId,
      isTrained: true,
    };
    try {
      localStorage.setItem(STORAGE_KEY_DATASET, JSON.stringify(safePersist));
    } catch {
      // ignore
    }
    setActiveDataset(newDatasetCtx);
    showToast(`Model trained for ${newDatasetCtx.industryName}`);
  };

  const handleResetToDefaultTelco = () => {
    setActivePrediction(null);
    setRecentPredictions([]);
    try {
      localStorage.removeItem(STORAGE_KEY_DATASET);
    } catch {
      // ignore
    }
    setActiveDataset(DEFAULT_TELCO_DATASET);
    showToast('Switched to Default IBM Telco Dataset');
  };

  const handleNewPrediction = (predResult, customerId = 'CUST-NEW') => {
    setActivePrediction(predResult);
    
    const newEntry = {
      customer_id: customerId,
      prediction: predResult.prediction,
      prediction_result: predResult.displayResult || (predResult.prediction === 'Churn' ? 'Likely to Churn' : 'Low Churn Risk'),
      risk_score: predResult.risk_score,
      risk_level: predResult.risk_level,
      probability: `${predResult.probability}%`
    };

    setRecentPredictions((prev) => [newEntry, ...prev.slice(0, 4)]);
    showToast("Prediction Completed Successfully");
  };

  const resetToDatasetOverview = () => {
    setActivePrediction(null);
    showToast("Restored to Dataset Overview");
  };

  if (authChecking) {
    return (
      <div className="min-h-screen bg-[#070b14] text-slate-300 flex items-center justify-center">
        <div className="flex items-center gap-3 text-sm font-medium">
          <Loader2 className="w-5 h-5 animate-spin text-cyan-400" />
          <span>Verifying session...</span>
        </div>
      </div>
    );
  }

  if (!authUser) {
    if (authView === 'register') {
      return (
        <RegisterCompany
          onAuthSuccess={handleAuthSuccess}
          onSwitchToLogin={() => setAuthView('login')}
        />
      );
    }
    return (
      <Login
        onAuthSuccess={handleAuthSuccess}
        onSwitchToRegister={() => setAuthView('register')}
      />
    );
  }

  return (
    <div className="h-screen overflow-hidden bg-[#090d16] text-slate-100 flex font-sans relative">
      <Sidebar
        activeTab={activeTab}
        setActiveTab={setActiveTab}
        activeDataset={activeDataset}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
        authUser={authUser}
        onLogout={handleLogout}
        loggingOut={loggingOut}
      />

      <div className="flex-1 flex flex-col min-w-0 h-full overflow-y-auto overflow-x-hidden">
        <Navbar
          activeTab={activeTab}
          setActiveTab={setActiveTab}
          activeDataset={activeDataset}
          onOpenMobileMenu={() => setMobileMenuOpen(true)}
          authUser={authUser}
          onLogout={handleLogout}
          loggingOut={loggingOut}
        />

      {/* TOAST NOTIFICATION */}
      <AnimatePresence>
        {toastMessage && (
          <motion.div
            initial={{ opacity: 0, y: -20, scale: 0.95 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -20, scale: 0.95 }}
            className="fixed top-20 right-6 z-50 bg-slate-900 text-white px-4 py-3 rounded-2xl shadow-xl border border-slate-700 flex items-center space-x-3 text-sm font-semibold"
          >
            <div className="w-6 h-6 rounded-full bg-emerald-500/20 text-emerald-400 flex items-center justify-center">
              <CheckCircle2 className="w-4 h-4" />
            </div>
            <span>{toastMessage}</span>
            <button
              onClick={() => setToastMessage(null)}
              className="text-slate-400 hover:text-white ml-2"
            >
              <X className="w-4 h-4" />
            </button>
          </motion.div>
        )}
      </AnimatePresence>

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 pt-6">
        {activeTab === 'dashboard' && (
          <Dashboard
            dashboardData={dashboardData}
            activeDataset={activeDataset}
            activePrediction={activePrediction}
            recentPredictions={recentPredictions}
            onResetOverview={resetToDatasetOverview}
            onNavigateToPrediction={() => setActiveTab('prediction')}
            onNavigateToSetup={['admin', 'analyst'].includes(authUser?.role) ? () => setActiveTab('setup') : null}
            onRefreshDashboard={() => fetchAllData(activeDataset)}
            userRole={authUser?.role}
          />
        )}

        {activeTab === 'customers' && ['admin', 'manager'].includes(authUser?.role) && (
          <Customers
            activeDataset={activeDataset}
            onNavigate={(tab) => setActiveTab(tab)}
          />
        )}

        {activeTab === 'analytics' && (
          <Analytics
            activeDataset={activeDataset}
            onSelectDataset={(dsItem) => {
              if (dsItem.mode === 'default_telco') {
                handleResetToDefaultTelco();
              } else {
                handleDatasetTrained({
                  mode: 'custom',
                  industry: dsItem.industry,
                  industryName: dsItem.industry_name,
                  datasetId: dsItem.dataset_id,
                  isTrained: true,
                });
              }
            }}
          />
        )}

        {activeTab === 'reports' && (
          <Reports
            activeDataset={activeDataset}
            onSelectDataset={(dsItem) => {
              if (dsItem.mode === 'default_telco') {
                handleResetToDefaultTelco();
              } else {
                handleDatasetTrained({
                  mode: 'custom',
                  industry: dsItem.industry,
                  industryName: dsItem.industry_name,
                  datasetId: dsItem.dataset_id,
                  isTrained: true,
                });
              }
            }}
          />
        )}

        {activeTab === 'prediction' && (
          <Prediction
            activeDataset={activeDataset}
            onPredictionSuccess={handleNewPrediction}
            activePrediction={activePrediction}
            onNavigateToSetup={['admin', 'analyst'].includes(authUser?.role) ? () => setActiveTab('setup') : null}
            onNavigate={(tab) => setActiveTab(tab)}
          />
        )}

        {activeTab === 'analysis' && (
          <ModelAnalysis
            modelAnalysisData={modelAnalysisData}
            activeDataset={activeDataset}
            onNavigate={(tab) => setActiveTab(tab)}
          />
        )}

        {activeTab === 'setup' && ['admin', 'analyst'].includes(authUser?.role) && (
          <DatasetSetup
            activeDataset={activeDataset}
            onDatasetTrained={handleDatasetTrained}
            onResetToDefaultTelco={handleResetToDefaultTelco}
            onNavigate={(tab) => setActiveTab(tab)}
          />
        )}

        {activeTab === 'users' && authUser?.role === 'admin' && (
          <UserManagement
            authUser={authUser}
            onShowToast={showToast}
          />
        )}
      </main>

      {/* CLEAN MINIMAL FOOTER */}
      <footer className="bg-[#0b111e] border-t border-slate-800/80 py-5 mt-auto">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-slate-400 font-medium">
            <div className="flex items-center space-x-2">
              <span className="font-bold text-slate-200 font-['Outfit'] text-sm">RetainSense: From Customer Churn Prediction to Intelligent Retention Decision-Making</span>
              <span className="text-slate-600">•</span>
              <span className="px-2 py-0.5 rounded-full bg-cyan-500/10 text-cyan-300 font-bold text-[10px] border border-cyan-500/30">
                AI Decision-Support Platform
              </span>
            </div>

            <div className="flex items-center space-x-3 text-slate-400">
              <span>
                <strong className="text-slate-200">Dataset:</strong>{' '}
                {activeDataset?.mode === 'custom'
                  ? `${activeDataset.industryName} (${activeDataset.datasetId})`
                  : 'IBM Telco Customer Churn'}
              </span>
              <span className="text-slate-600">•</span>
              <span><strong className="text-slate-200">Tech Stack:</strong> React, Flask, Scikit-Learn, XGBoost, SHAP</span>
            </div>
          </div>
        </div>
      </footer>
      </div>
    </div>
  );
}

export default App;
