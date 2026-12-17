import React, { useState } from 'react';
import axios from 'axios';
import {
  Activity,
  ArrowLeft,
  Building2,
  Eye,
  EyeOff,
  Loader2,
  Lock,
  Mail,
  ShieldCheck,
  User,
} from 'lucide-react';
import { StateNotice } from '../components/ui/DesignSystem';
import { ensureCsrfToken, setCsrfToken } from '../utils/authClient';

const RegisterCompany = ({ onAuthSuccess, onSwitchToLogin }) => {
  const [companyName, setCompanyName] = useState('');
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState(null);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setErrorMsg(null);

    if (companyName.trim().length < 2) {
      setErrorMsg('Company name must be at least 2 characters.');
      return;
    }
    if (fullName.trim().length < 2) {
      setErrorMsg('Full name must be at least 2 characters.');
      return;
    }
    const cleanEmail = email.trim().toLowerCase();
    if (!cleanEmail || !cleanEmail.includes('@')) {
      setErrorMsg('Please enter a valid work email address.');
      return;
    }
    if (password.length < 8 || !/[A-Za-z]/.test(password) || !/\d/.test(password)) {
      setErrorMsg('Password must be at least 8 characters and include a letter and a number.');
      return;
    }
    if (password !== confirmPassword) {
      setErrorMsg('Password and confirm password do not match.');
      return;
    }

    setSubmitting(true);
    try {
      await ensureCsrfToken();
      const res = await axios.post('/api/auth/register-company', {
        company_name: companyName.trim(),
        full_name: fullName.trim(),
        email: cleanEmail,
        password,
        confirm_password: confirmPassword,
      });
      if (res.data?.csrf_token) {
        setCsrfToken(res.data.csrf_token);
      }
      if (res.data?.status === 'success' && res.data?.user) {
        onAuthSuccess(res.data.user);
      } else {
        setErrorMsg(res.data?.message || 'Company registration failed.');
      }
    } catch (err) {
      setErrorMsg(
        err?.response?.data?.message ||
          err?.message ||
          'Unable to complete company registration.'
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#070b14] text-slate-100 flex flex-col items-center justify-center px-4 py-10 sm:px-6">
      <div className="w-full max-w-[540px] space-y-7">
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

        {/* Registration Card */}
        <div className="rounded-2xl bg-[#0f1623] border border-slate-800/90 shadow-[0_20px_50px_-12px_rgba(2,6,23,0.85)] p-7 sm:p-8 space-y-6">
          <div className="flex items-start justify-between gap-3">
            <div className="space-y-1">
              <h2 className="text-xl font-bold text-white font-['Outfit'] tracking-tight">
                Register your company
              </h2>
              <p className="text-xs text-slate-400 leading-relaxed">
                Creates your organization workspace and initializes the primary administrator account.
              </p>
            </div>
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-semibold bg-cyan-500/10 text-cyan-300 border border-cyan-500/30 shrink-0">
              <ShieldCheck className="w-3.5 h-3.5" />
              Admin Setup
            </span>
          </div>

          {errorMsg && (
            <StateNotice
              tone="danger"
              title="Registration Error"
              message={errorMsg}
            />
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label
                htmlFor="reg-company"
                className="block text-xs font-semibold text-slate-300 mb-2"
              >
                Company Name
              </label>
              <div className="relative">
                <Building2 className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  id="reg-company"
                  type="text"
                  required
                  value={companyName}
                  onChange={(e) => {
                    setCompanyName(e.target.value);
                    setErrorMsg(null);
                  }}
                  placeholder="Acme Technologies Pvt. Ltd."
                  className="rs-input w-full pl-11 pr-4 py-3 text-sm bg-[#090e1a] border-slate-700/80 placeholder:text-slate-500"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label
                  htmlFor="reg-fullname"
                  className="block text-xs font-semibold text-slate-300 mb-2"
                >
                  Full Name
                </label>
                <div className="relative">
                  <User className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                  <input
                    id="reg-fullname"
                    type="text"
                    required
                    value={fullName}
                    onChange={(e) => {
                      setFullName(e.target.value);
                      setErrorMsg(null);
                    }}
                    placeholder="Alex Morgan"
                    className="rs-input w-full pl-11 pr-4 py-3 text-sm bg-[#090e1a] border-slate-700/80 placeholder:text-slate-500"
                  />
                </div>
              </div>

              <div>
                <label
                  htmlFor="reg-email"
                  className="block text-xs font-semibold text-slate-300 mb-2"
                >
                  Work Email
                </label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                  <input
                    id="reg-email"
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
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label
                  htmlFor="reg-password"
                  className="block text-xs font-semibold text-slate-300 mb-2"
                >
                  Password
                </label>
                <div className="relative">
                  <Lock className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                  <input
                    id="reg-password"
                    type={showPassword ? 'text' : 'password'}
                    autoComplete="new-password"
                    required
                    value={password}
                    onChange={(e) => {
                      setPassword(e.target.value);
                      setErrorMsg(null);
                    }}
                    placeholder="Create password"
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

              <div>
                <label
                  htmlFor="reg-confirm-password"
                  className="block text-xs font-semibold text-slate-300 mb-2"
                >
                  Confirm Password
                </label>
                <div className="relative">
                  <Lock className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                  <input
                    id="reg-confirm-password"
                    type={showPassword ? 'text' : 'password'}
                    autoComplete="new-password"
                    required
                    value={confirmPassword}
                    onChange={(e) => {
                      setConfirmPassword(e.target.value);
                      setErrorMsg(null);
                    }}
                    placeholder="Confirm password"
                    className="rs-input w-full pl-11 pr-4 py-3 text-sm bg-[#090e1a] border-slate-700/80 placeholder:text-slate-500"
                  />
                </div>
              </div>
            </div>

            <p className="text-[11px] text-slate-400">
              Use at least 8 characters with at least one letter and one number.
            </p>

            <button
              type="submit"
              disabled={submitting}
              className="rs-btn-primary w-full py-3 text-sm font-semibold rounded-xl justify-center mt-1"
            >
              {submitting ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>Creating Organization...</span>
                </>
              ) : (
                <span>Create Company Workspace</span>
              )}
            </button>
          </form>

          <div className="pt-5 border-t border-slate-800/80 space-y-3">
            <p className="text-xs text-slate-400 text-center">
              Already have an organization workspace?
            </p>
            <button
              type="button"
              onClick={onSwitchToLogin}
              className="w-full py-2.5 px-4 rounded-xl border border-slate-700/80 bg-slate-900/70 hover:bg-slate-800/90 hover:border-cyan-500/40 text-xs font-semibold text-cyan-300 transition-colors flex items-center justify-center gap-2 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400/60"
            >
              <ArrowLeft className="w-3.5 h-3.5" />
              <span>Back to Sign In</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};

export default RegisterCompany;
