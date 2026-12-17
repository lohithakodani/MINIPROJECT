import React, { useState } from 'react';
import axios from 'axios';
import { Activity, ArrowRight, Building2, Eye, EyeOff, Loader2, Lock, Mail } from 'lucide-react';
import { StateNotice } from '../components/ui/DesignSystem';
import { ensureCsrfToken, setCsrfToken } from '../utils/authClient';

const Login = ({ onAuthSuccess, onSwitchToRegister }) => {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState(null);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setErrorMsg(null);

    const trimmedEmail = email.trim().toLowerCase();
    if (!trimmedEmail || !trimmedEmail.includes('@')) {
      setErrorMsg('Please enter a valid work email address.');
      return;
    }
    if (!password) {
      setErrorMsg('Please enter your password.');
      return;
    }

    setSubmitting(true);
    try {
      await ensureCsrfToken();
      const res = await axios.post('/api/auth/login', {
        email: trimmedEmail,
        password,
      });
      if (res.data?.csrf_token) {
        setCsrfToken(res.data.csrf_token);
      }
      if (res.data?.status === 'success' && res.data?.user) {
        onAuthSuccess(res.data.user);
      } else {
        setErrorMsg(res.data?.message || 'Unable to sign in.');
      }
    } catch (err) {
      setErrorMsg(
        err?.response?.data?.message ||
          err?.message ||
          'Sign in failed. Please check your credentials.'
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#070b14] text-slate-100 flex flex-col items-center justify-center px-4 py-10 sm:px-6">
      <div className="w-full max-w-[440px] space-y-7">
        {/* Brand Lockup */}
        <div className="flex flex-col items-center text-center space-y-2.5">
          <div className="flex items-center gap-3">
            <div className="w-11 h-11 rounded-xl rs-accent-gradient text-white flex items-center justify-center shadow-lg shadow-cyan-500/20">
              <Activity className="w-5 h-5" />
            </div>
            <div className="text-left">
              <h1 className="text-2xl font-extrabold text-white font-['Outfit'] tracking-tight leading-none">
                Retain<span className="text-cyan-400">Sense</span>
              </h1>
              <p className="text-[11px] font-medium text-slate-400 mt-1">
                Customer Retention Intelligence
              </p>
            </div>
          </div>
        </div>

        {/* Auth Card */}
        <div className="rounded-2xl bg-[#0f1623] border border-slate-800/90 shadow-[0_20px_50px_-12px_rgba(2,6,23,0.85)] p-7 sm:p-8 space-y-6">
          <div className="space-y-1">
            <h2 className="text-xl font-bold text-white font-['Outfit'] tracking-tight">
              Sign in to your workspace
            </h2>
            <p className="text-xs text-slate-400 leading-relaxed">
              Enter your company administrator credentials to access churn analytics and predictions.
            </p>
          </div>

          {errorMsg && (
            <StateNotice
              tone="danger"
              title="Authentication Failed"
              message={errorMsg}
            />
          )}

          <form onSubmit={handleSubmit} className="space-y-5">
            <div>
              <label
                htmlFor="login-email"
                className="block text-xs font-semibold text-slate-300 mb-2"
              >
                Work Email
              </label>
              <div className="relative">
                <Mail className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  id="login-email"
                  type="email"
                  autoComplete="email"
                  required
                  value={email}
                  onChange={(e) => {
                    setEmail(e.target.value);
                    setErrorMsg(null);
                  }}
                  placeholder="name@company.com"
                  className="rs-input w-full pl-11 pr-4 py-3 text-sm bg-[#090e1a] border-slate-700/80 placeholder:text-slate-500"
                />
              </div>
            </div>

            <div>
              <label
                htmlFor="login-password"
                className="block text-xs font-semibold text-slate-300 mb-2"
              >
                Password
              </label>
              <div className="relative">
                <Lock className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  id="login-password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(e) => {
                    setPassword(e.target.value);
                    setErrorMsg(null);
                  }}
                  placeholder="Enter your password"
                  className="rs-input w-full pl-11 pr-11 py-3 text-sm bg-[#090e1a] border-slate-700/80 placeholder:text-slate-500"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  className="absolute right-3.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-200 transition-colors cursor-pointer p-0.5 rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400/60"
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="rs-btn-primary w-full py-3 text-sm font-semibold rounded-xl justify-center"
            >
              {submitting ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>Signing in...</span>
                </>
              ) : (
                <>
                  <span>Sign In</span>
                  <ArrowRight className="w-4 h-4" />
                </>
              )}
            </button>
          </form>

          <div className="pt-5 border-t border-slate-800/80 space-y-3">
            <p className="text-xs text-slate-400 text-center">
              New to RetainSense? Create your organization workspace.
            </p>
            <button
              type="button"
              onClick={onSwitchToRegister}
              className="w-full py-2.5 px-4 rounded-xl border border-slate-700/80 bg-slate-900/70 hover:bg-slate-800/90 hover:border-cyan-500/40 text-xs font-semibold text-cyan-300 transition-colors flex items-center justify-center gap-2 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400/60"
            >
              <Building2 className="w-3.5 h-3.5" />
              <span>Register a Company</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};

export default Login;
