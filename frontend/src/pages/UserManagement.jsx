import React, { useState, useEffect, useMemo } from 'react';
import axios from 'axios';
import {
  CheckCircle2,
  Eye,
  EyeOff,
  Loader2,
  Power,
  RefreshCw,
  Search,
  Shield,
  UserCheck,
  UserPlus,
  Users,
  X,
} from 'lucide-react';
import {
  ChartCard,
  KpiCard,
  PageHeader,
  StateNotice,
  StatusBadge,
} from '../components/ui/DesignSystem';
import { ensureCsrfToken } from '../utils/authClient';

const ROLE_LABELS = {
  admin: 'Admin',
  manager: 'Manager',
  analyst: 'Analyst',
};

const formatRole = (role) => ROLE_LABELS[String(role || '').toLowerCase()] || String(role || 'Unknown');

const formatDate = (isoString) => {
  if (!isoString) return 'N/A';
  const d = new Date(isoString);
  if (Number.isNaN(d.getTime())) return 'N/A';
  return d.toLocaleDateString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  });
};

const UserManagement = ({ authUser, onShowToast }) => {
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState(null);
  const [successMsg, setSuccessMsg] = useState(null);

  const [searchQuery, setSearchQuery] = useState('');
  const [roleFilter, setRoleFilter] = useState('all');

  const [showAddModal, setShowAddModal] = useState(false);
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [role, setRole] = useState('analyst');
  const [showPassword, setShowPassword] = useState(false);
  const [creating, setCreating] = useState(false);
  const [formError, setFormError] = useState(null);

  const [busyUserId, setBusyUserId] = useState(null);
  const [selectedUser, setSelectedUser] = useState(null);

  const fetchUsers = async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await axios.get('/api/admin/users');
      if (res.data?.status === 'success') {
        setUsers(res.data.users || []);
      } else {
        setErrorMsg(res.data?.message || 'Unable to load organization employees.');
      }
    } catch (err) {
      setErrorMsg(
        err?.response?.data?.message ||
          err?.message ||
          'Failed to load organization employees.'
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchUsers();
  }, []);

  const summary = useMemo(() => {
    const total = users.length;
    const active = users.filter((u) => u.is_active).length;
    const analysts = users.filter((u) => u.role === 'analyst').length;
    const managers = users.filter((u) => u.role === 'manager').length;
    return { total, active, analysts, managers };
  }, [users]);

  const filteredUsers = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return users.filter((u) => {
      const matchesRole = roleFilter === 'all' || u.role === roleFilter;
      const matchesQuery =
        !q ||
        String(u.full_name || '').toLowerCase().includes(q) ||
        String(u.email || '').toLowerCase().includes(q);
      return matchesRole && matchesQuery;
    });
  }, [users, searchQuery, roleFilter]);

  const resetAddForm = () => {
    setFullName('');
    setEmail('');
    setPassword('');
    setConfirmPassword('');
    setRole('analyst');
    setShowPassword(false);
    setFormError(null);
  };

  const handleCreateEmployee = async (e) => {
    e.preventDefault();
    setFormError(null);
    setSuccessMsg(null);

    if (fullName.trim().length < 2) {
      setFormError('Full name must be at least 2 characters.');
      return;
    }
    const cleanEmail = email.trim().toLowerCase();
    if (!cleanEmail || !cleanEmail.includes('@')) {
      setFormError('Please enter a valid work email address.');
      return;
    }
    if (password.length < 8 || !/[A-Za-z]/.test(password) || !/\d/.test(password)) {
      setFormError('Password must be at least 8 characters and include a letter and a number.');
      return;
    }
    if (password !== confirmPassword) {
      setFormError('Password and confirm password do not match.');
      return;
    }

    setCreating(true);
    try {
      await ensureCsrfToken();
      const res = await axios.post('/api/admin/users', {
        full_name: fullName.trim(),
        email: cleanEmail,
        password,
        confirm_password: confirmPassword,
        role,
      });
      if (res.data?.status === 'success' && res.data?.user) {
        setUsers((prev) => [res.data.user, ...prev]);
        const msg = res.data?.message || `Added ${res.data.user.full_name} (${formatRole(res.data.user.role)}).`;
        setSuccessMsg(msg);
        if (onShowToast) onShowToast(msg);
        resetAddForm();
        setShowAddModal(false);
      } else {
        setFormError(res.data?.message || 'Unable to create employee account.');
      }
    } catch (err) {
      setFormError(
        err?.response?.data?.message ||
          err?.message ||
          'Failed to create employee account.'
      );
    } finally {
      setCreating(false);
    }
  };

  const handleRoleChange = async (targetUser, nextRole) => {
    if (!targetUser || targetUser.role === nextRole) return;
    setErrorMsg(null);
    setSuccessMsg(null);
    setBusyUserId(targetUser.user_id);
    try {
      await ensureCsrfToken();
      const res = await axios.patch(`/api/admin/users/${targetUser.user_id}/role`, {
        role: nextRole,
      });
      if (res.data?.status === 'success' && res.data?.user) {
        setUsers((prev) =>
          prev.map((u) => (u.user_id === targetUser.user_id ? res.data.user : u))
        );
        if (selectedUser?.user_id === targetUser.user_id) {
          setSelectedUser(res.data.user);
        }
        const msg = res.data?.message || `Updated role for ${targetUser.full_name}.`;
        setSuccessMsg(msg);
        if (onShowToast) onShowToast(msg);
      }
    } catch (err) {
      setErrorMsg(
        err?.response?.data?.message ||
          err?.message ||
          'Failed to update employee role.'
      );
    } finally {
      setBusyUserId(null);
    }
  };

  const handleToggleStatus = async (targetUser) => {
    if (!targetUser) return;
    setErrorMsg(null);
    setSuccessMsg(null);
    setBusyUserId(targetUser.user_id);
    try {
      await ensureCsrfToken();
      const res = await axios.patch(`/api/admin/users/${targetUser.user_id}/status`, {
        is_active: !targetUser.is_active,
      });
      if (res.data?.status === 'success' && res.data?.user) {
        setUsers((prev) =>
          prev.map((u) => (u.user_id === targetUser.user_id ? res.data.user : u))
        );
        if (selectedUser?.user_id === targetUser.user_id) {
          setSelectedUser(res.data.user);
        }
        const msg = res.data?.message || 'Updated account status.';
        setSuccessMsg(msg);
        if (onShowToast) onShowToast(msg);
      }
    } catch (err) {
      setErrorMsg(
        err?.response?.data?.message ||
          err?.message ||
          'Failed to update account status.'
      );
    } finally {
      setBusyUserId(null);
    }
  };

  return (
    <div className="space-y-6 pb-8">
      <PageHeader
        title="User Management"
        subtitle={`Manage employee accounts, roles, and access for ${authUser?.organization?.name || 'your organization'}.`}
        badge="Admin Only"
        actions={
          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={fetchUsers}
              disabled={loading}
              className="rs-btn-secondary"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
              <span>Refresh</span>
            </button>
            <button
              type="button"
              onClick={() => {
                resetAddForm();
                setShowAddModal(true);
              }}
              className="rs-btn-primary"
            >
              <UserPlus className="w-3.5 h-3.5" />
              <span>Add Employee</span>
            </button>
          </div>
        }
      />

      {/* Summary KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          title="Organization Users"
          value={summary.total}
          subtitle="Total registered members"
          icon={Users}
          accent="cyan"
        />
        <KpiCard
          title="Active Accounts"
          value={summary.active}
          subtitle={`${summary.total - summary.active} deactivated`}
          icon={UserCheck}
          accent="emerald"
        />
        <KpiCard
          title="Analysts"
          value={summary.analysts}
          subtitle="Analytics & reporting access"
          icon={Shield}
          accent="blue"
        />
        <KpiCard
          title="Managers"
          value={summary.managers}
          subtitle="Retention decision-makers"
          icon={CheckCircle2}
          accent="violet"
        />
      </div>

      {errorMsg && (
        <StateNotice
          tone="danger"
          title="User Management Error"
          message={errorMsg}
        />
      )}

      {successMsg && (
        <StateNotice
          tone="success"
          title="Action Completed"
          message={successMsg}
        />
      )}

      {/* Directory Table */}
      <ChartCard
        title="Organization Directory"
        subtitle="Only employees belonging to your organization are listed here."
        icon={Users}
        action={
          <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2.5 w-full sm:w-auto">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search name or email..."
                className="rs-input pl-9 pr-3 py-1.5 text-xs w-full sm:w-56"
              />
            </div>
            <select
              value={roleFilter}
              onChange={(e) => setRoleFilter(e.target.value)}
              className="rs-input py-1.5 px-3 text-xs w-full sm:w-36"
            >
              <option value="all">All Roles</option>
              <option value="admin">Admin</option>
              <option value="manager">Manager</option>
              <option value="analyst">Analyst</option>
            </select>
          </div>
        }
      >
        {loading ? (
          <div className="py-12 flex items-center justify-center gap-2.5 text-slate-400 text-sm">
            <Loader2 className="w-5 h-5 animate-spin text-cyan-400" />
            <span>Loading organization directory...</span>
          </div>
        ) : filteredUsers.length === 0 ? (
          <StateNotice
            tone="neutral"
            title="No Matching Employees"
            message={
              users.length === 0
                ? 'No users found in your organization yet. Click "Add Employee" to create Analyst or Manager accounts.'
                : 'No employees match the current search or role filter.'
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400 uppercase tracking-wider font-semibold">
                  <th className="py-3 px-3">Employee Name</th>
                  <th className="py-3 px-3">Email</th>
                  <th className="py-3 px-3">Role</th>
                  <th className="py-3 px-3">Account Status</th>
                  <th className="py-3 px-3">Registration Date</th>
                  <th className="py-3 px-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {filteredUsers.map((u) => {
                  const isSelf = u.user_id === authUser?.user_id;
                  const isAdminAccount = u.role === 'admin';
                  const isBusy = busyUserId === u.user_id;

                  return (
                    <tr key={u.user_id} className="hover:bg-slate-900/50 transition-colors">
                      <td className="py-3 px-3">
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-slate-100">{u.full_name}</span>
                          {isSelf && <StatusBadge tone="info">You</StatusBadge>}
                        </div>
                      </td>
                      <td className="py-3 px-3 text-slate-300 font-mono text-[11px]">{u.email}</td>
                      <td className="py-3 px-3">
                        {isAdminAccount ? (
                          <StatusBadge tone="violet">Admin</StatusBadge>
                        ) : (
                          <select
                            aria-label={`Role for ${u.full_name}`}
                            value={u.role}
                            disabled={isBusy}
                            onChange={(e) => handleRoleChange(u, e.target.value)}
                            className="rs-input py-1 px-2.5 text-xs w-28"
                          >
                            <option value="analyst">Analyst</option>
                            <option value="manager">Manager</option>
                          </select>
                        )}
                      </td>
                      <td className="py-3 px-3">
                        <StatusBadge tone={u.is_active ? 'success' : 'danger'}>
                          {u.is_active ? 'Active' : 'Inactive'}
                        </StatusBadge>
                      </td>
                      <td className="py-3 px-3 text-slate-400">{formatDate(u.created_at)}</td>
                      <td className="py-3 px-3">
                        <div className="flex items-center justify-end gap-2">
                          <button
                            type="button"
                            onClick={() => setSelectedUser(u)}
                            className="px-2.5 py-1.5 rounded-lg bg-slate-800/80 hover:bg-slate-800 border border-slate-700/80 text-[11px] font-semibold text-slate-200 transition-colors cursor-pointer"
                          >
                            Details
                          </button>
                          {!isSelf && !isAdminAccount ? (
                            <button
                              type="button"
                              disabled={isBusy}
                              onClick={() => handleToggleStatus(u)}
                              className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border text-[11px] font-semibold transition-colors cursor-pointer disabled:opacity-50 ${
                                u.is_active
                                  ? 'bg-rose-500/10 hover:bg-rose-500/20 border-rose-500/30 text-rose-300'
                                  : 'bg-emerald-500/10 hover:bg-emerald-500/20 border-emerald-500/30 text-emerald-300'
                              }`}
                            >
                              <Power className="w-3 h-3" />
                              <span>{u.is_active ? 'Deactivate' : 'Activate'}</span>
                            </button>
                          ) : (
                            <span className="text-[11px] text-slate-500 px-2">Protected</span>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </ChartCard>

      {/* Add Employee Modal */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/80 backdrop-blur-xs">
          <div className="w-full max-w-md max-h-[90vh] overflow-y-auto rounded-2xl bg-[#0f1623] border border-slate-800 shadow-2xl p-6 space-y-5">
            <div className="flex items-start justify-between gap-3 border-b border-slate-800 pb-3.5">
              <div>
                <h3 className="text-lg font-bold text-white font-['Outfit']">Add Employee Account</h3>
                <p className="text-xs text-slate-400 mt-0.5">
                  Create temporary login credentials for an Analyst or Manager in your organization.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowAddModal(false)}
                className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {formError && (
              <StateNotice
                tone="danger"
                title="Validation Error"
                message={formError}
              />
            )}

            <form onSubmit={handleCreateEmployee} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1.5">
                  Full Name
                </label>
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => {
                    setFullName(e.target.value);
                    setFormError(null);
                  }}
                  placeholder="Priya Sharma"
                  className="rs-input py-2.5 text-sm"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1.5">
                  Work Email
                </label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => {
                    setEmail(e.target.value);
                    setFormError(null);
                  }}
                  placeholder="priya@company.com"
                  className="rs-input py-2.5 text-sm"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1.5">
                  Assigned Role
                </label>
                <select
                  value={role}
                  onChange={(e) => setRole(e.target.value)}
                  className="rs-input py-2.5 text-sm"
                >
                  <option value="analyst">Analyst</option>
                  <option value="manager">Manager</option>
                </select>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                <div>
                  <label className="block text-xs font-semibold text-slate-300 mb-1.5">
                    Temporary Password
                  </label>
                  <div className="relative">
                    <input
                      type={showPassword ? 'text' : 'password'}
                      required
                      value={password}
                      onChange={(e) => {
                        setPassword(e.target.value);
                        setFormError(null);
                      }}
                      placeholder="Min 8 chars"
                      className="rs-input py-2.5 pr-10 text-sm"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((prev) => !prev)}
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-200 cursor-pointer"
                    >
                      {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-300 mb-1.5">
                    Confirm Password
                  </label>
                  <input
                    type={showPassword ? 'text' : 'password'}
                    required
                    value={confirmPassword}
                    onChange={(e) => {
                      setConfirmPassword(e.target.value);
                      setFormError(null);
                    }}
                    placeholder="Re-enter password"
                    className="rs-input py-2.5 text-sm"
                  />
                </div>
              </div>

              <p className="text-[11px] text-slate-400">
                Password must be at least 8 characters with at least one letter and one number.
              </p>

              <div className="flex items-center justify-end gap-2.5 pt-2 border-t border-slate-800">
                <button
                  type="button"
                  onClick={() => setShowAddModal(false)}
                  className="rs-btn-secondary"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={creating}
                  className="rs-btn-primary"
                >
                  {creating ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" />
                      <span>Creating...</span>
                    </>
                  ) : (
                    <>
                      <UserPlus className="w-4 h-4" />
                      <span>Create Employee</span>
                    </>
                  )}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Employee Detail Modal */}
      {selectedUser && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/80 backdrop-blur-xs">
          <div className="w-full max-w-md max-h-[90vh] overflow-y-auto rounded-2xl bg-[#0f1623] border border-slate-800 shadow-2xl p-6 space-y-5">
            <div className="flex items-start justify-between gap-3 border-b border-slate-800 pb-3.5">
              <div>
                <h3 className="text-lg font-bold text-white font-['Outfit']">Employee Details</h3>
                <p className="text-xs text-slate-400 mt-0.5">
                  Account metadata within {authUser?.organization?.name || 'your organization'}.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedUser(null)}
                className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="space-y-3 text-xs">
              <div className="rs-surface-muted p-3.5 rounded-xl flex items-center justify-between">
                <span className="text-slate-400">Full Name</span>
                <span className="font-semibold text-slate-100">{selectedUser.full_name}</span>
              </div>
              <div className="rs-surface-muted p-3.5 rounded-xl flex items-center justify-between">
                <span className="text-slate-400">Email</span>
                <span className="font-mono text-slate-200">{selectedUser.email}</span>
              </div>
              <div className="rs-surface-muted p-3.5 rounded-xl flex items-center justify-between">
                <span className="text-slate-400">Role</span>
                <StatusBadge tone={selectedUser.role === 'admin' ? 'violet' : 'info'}>
                  {formatRole(selectedUser.role)}
                </StatusBadge>
              </div>
              <div className="rs-surface-muted p-3.5 rounded-xl flex items-center justify-between">
                <span className="text-slate-400">Account Status</span>
                <StatusBadge tone={selectedUser.is_active ? 'success' : 'danger'}>
                  {selectedUser.is_active ? 'Active' : 'Inactive'}
                </StatusBadge>
              </div>
              <div className="rs-surface-muted p-3.5 rounded-xl flex items-center justify-between">
                <span className="text-slate-400">Registered On</span>
                <span className="text-slate-200">{formatDate(selectedUser.created_at)}</span>
              </div>
              <div className="rs-surface-muted p-3.5 rounded-xl flex items-center justify-between">
                <span className="text-slate-400">User ID</span>
                <span className="font-mono text-slate-400">{selectedUser.user_id}</span>
              </div>
            </div>

            <div className="flex justify-end pt-2 border-t border-slate-800">
              <button
                type="button"
                onClick={() => setSelectedUser(null)}
                className="rs-btn-secondary"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default UserManagement;
