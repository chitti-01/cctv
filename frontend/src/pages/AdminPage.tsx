import React, { useCallback, useEffect, useState } from 'react';
import { Activity, Shield, Settings as SettingsIcon, UserPlus, Users } from 'lucide-react';
import { apiRequest, ApiError } from '../api/client';
import { useAuth } from '../contexts/AuthContext';
import { useToast } from '../contexts/ToastContext';
import type {
  AdminStats,
  AppSettingItem,
  AuditLogEntry,
  ProviderInfo,
  RoleInfo,
  RoleName,
  User,
} from '../types';
import { Badge, statusTone } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { Input, Select } from '../components/ui/FormFields';
import { ConfirmDialog, Modal } from '../components/ui/Modal';
import { formatBytes, formatDateTime, formatLabel } from '../utils/format';

type AdminTab = 'users' | 'overview' | 'audit' | 'settings';

export const AdminPage: React.FC = () => {
  const { user: currentUser, hasPermission } = useAuth();
  const { notify } = useToast();
  const [tab, setTab] = useState<AdminTab>('users');

  const [users, setUsers] = useState<User[]>([]);
  const [roles, setRoles] = useState<RoleInfo[]>([]);
  const [stats, setStats] = useState<AdminStats | null>(null);
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);
  const [auditFilterAction, setAuditFilterAction] = useState('');
  const [auditFilterActor, setAuditFilterActor] = useState('');
  const [settingsList, setSettingsList] = useState<AppSettingItem[]>([]);
  const [providers, setProviders] = useState<ProviderInfo[]>([]);

  const [createOpen, setCreateOpen] = useState(false);
  const [newUserForm, setNewUserForm] = useState({
    full_name: '',
    email: '',
    password: '',
    role_name: 'security_officer' as RoleName,
    badge_number: '',
    department: '',
  });
  const [creatingUser, setCreatingUser] = useState(false);

  const [toggleTarget, setToggleTarget] = useState<User | null>(null);
  const [toggling, setToggling] = useState(false);

  const [settingsSaving, setSettingsSaving] = useState(false);
  const [selfReg, setSelfReg] = useState(false);
  const [maxUploadMb, setMaxUploadMb] = useState(25);
  const [retentionDays, setRetentionDays] = useState(365);

  const canManageAllUsers = hasPermission('users:manage_all');
  const canManageSettings = hasPermission('settings:manage');

  const loadAllAdminData = useCallback(async () => {
    try {
      const [uList, rList, st, stgs, provs] = await Promise.all([
        apiRequest<User[]>('/admin/users'),
        apiRequest<RoleInfo[]>('/admin/roles'),
        apiRequest<AdminStats>('/admin/stats'),
        apiRequest<AppSettingItem[]>('/admin/settings'),
        apiRequest<ProviderInfo[]>('/processing/providers'),
      ]);
      setUsers(uList);
      setRoles(rList);
      setStats(st);
      setSettingsList(stgs);
      setProviders(provs);

      const sr = stgs.find((s) => s.key === 'allow_self_registration');
      const mu = stgs.find((s) => s.key === 'max_upload_size_mb');
      const rd = stgs.find((s) => s.key === 'retention_policy_days');
      if (sr) setSelfReg(Boolean(sr.value));
      if (mu && typeof mu.value === 'number') setMaxUploadMb(mu.value);
      if (rd && typeof rd.value === 'number') setRetentionDays(rd.value);
    } catch (err) {
      notify('Admin load error', err instanceof Error ? err.message : 'Unable to load admin data', 'error');
    }
  }, [notify]);

  const loadAuditLogs = useCallback(async () => {
    const qs = new URLSearchParams();
    if (auditFilterAction.trim()) qs.set('action', auditFilterAction.trim());
    if (auditFilterActor.trim()) qs.set('actor_email', auditFilterActor.trim());
    qs.set('limit', '150');
    try {
      const res = await apiRequest<{ items: AuditLogEntry[]; total: number }>(`/admin/audit-logs?${qs.toString()}`);
      setAuditLogs(res.items);
    } catch {
      // noop
    }
  }, [auditFilterAction, auditFilterActor]);

  useEffect(() => {
    loadAllAdminData();
  }, [loadAllAdminData]);

  useEffect(() => {
    if (tab === 'audit') loadAuditLogs();
  }, [tab, loadAuditLogs]);

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreatingUser(true);
    try {
      await apiRequest<User>('/admin/users', {
        method: 'POST',
        body: JSON.stringify({
          ...newUserForm,
          badge_number: newUserForm.badge_number || null,
          department: newUserForm.department || null,
        }),
      });
      notify('User provisioned', 'Account created and audited.', 'success');
      setCreateOpen(false);
      setNewUserForm({
        full_name: '',
        email: '',
        password: '',
        role_name: 'security_officer',
        badge_number: '',
        department: '',
      });
      loadAllAdminData();
    } catch (err) {
      notify('Creation failed', err instanceof ApiError ? err.message : 'Unable to create user', 'error');
    } finally {
      setCreatingUser(false);
    }
  };

  const handleRoleChange = async (userId: string, roleName: string) => {
    try {
      await apiRequest<User>(`/admin/users/${userId}`, {
        method: 'PATCH',
        body: JSON.stringify({ role_name: roleName }),
      });
      notify('Role updated', 'User permissions updated and audited.', 'success');
      loadAllAdminData();
    } catch (err) {
      notify('Update failed', err instanceof ApiError ? err.message : 'Unable to change role', 'error');
    }
  };

  const handleConfirmToggleActive = async () => {
    if (!toggleTarget) return;
    setToggling(true);
    try {
      await apiRequest<User>(`/admin/users/${toggleTarget.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ is_active: !toggleTarget.is_active }),
      });
      notify(
        toggleTarget.is_active ? 'User deactivated' : 'User activated',
        `${toggleTarget.email} status updated.`,
        'success'
      );
      setToggleTarget(null);
      loadAllAdminData();
    } catch (err) {
      notify('Action failed', err instanceof ApiError ? err.message : 'Unable to update status', 'error');
    } finally {
      setToggling(false);
    }
  };

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    setSettingsSaving(true);
    try {
      await apiRequest<AppSettingItem[]>('/admin/settings', {
        method: 'PATCH',
        body: JSON.stringify({
          allow_self_registration: selfReg,
          max_upload_size_mb: maxUploadMb,
          retention_policy_days: retentionDays,
        }),
      });
      notify('Settings saved', 'Institutional policy settings updated.', 'success');
      loadAllAdminData();
    } catch (err) {
      notify('Save failed', err instanceof ApiError ? err.message : 'Unable to update settings', 'error');
    } finally {
      setSettingsSaving(false);
    }
  };

  const tabs: Array<{ id: AdminTab; label: string; icon: React.ComponentType<{ className?: string }> }> = [
    { id: 'users', label: 'Users & Roles', icon: Users },
    { id: 'overview', label: 'Overview & Storage', icon: Activity },
    { id: 'audit', label: 'Audit Logs', icon: Shield },
    { id: 'settings', label: 'Application Settings', icon: SettingsIcon },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-[#F5F0EC]">System Administration</h1>
          <p className="text-sm text-[#A79E9C] mt-1">
            Manage authorized personnel, institutional roles, audit trails, and evidence retention settings.
          </p>
        </div>
        {tab === 'users' && (
          <Button icon={<UserPlus className="h-4 w-4" />} onClick={() => setCreateOpen(true)}>
            Provision User
          </Button>
        )}
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-[#D3C3B9]/12 pb-3">
        {tabs.map((t) => {
          const Icon = t.icon;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setTab(t.id)}
              className={`inline-flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-semibold transition-colors cursor-pointer ${
                tab === t.id
                  ? 'bg-[#B58863] text-[#161616]'
                  : 'bg-[#1E2326] text-[#D3C3B9] hover:bg-[#3D4D55]/40'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {t.label}
            </button>
          );
        })}
      </div>

      {/* Tab 1: Users & Roles */}
      {tab === 'users' && (
        <div className="space-y-6">
          <Card className="overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-[#D3C3B9]/12 bg-[#161616]/60 text-[11px] uppercase tracking-wider text-[#A79E9C]">
                    <th className="py-3 px-4">Personnel</th>
                    <th className="py-3 px-4">Badge / Dept</th>
                    <th className="py-3 px-4">Role</th>
                    <th className="py-3 px-4">Status</th>
                    <th className="py-3 px-4">Last Login</th>
                    <th className="py-3 px-4 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#D3C3B9]/10 text-sm">
                  {users.map((u) => {
                    const isSelf = u.id === currentUser?.id;
                    const targetIsSuper = u.role === 'super_admin';
                    const locked = targetIsSuper && !canManageAllUsers;
                    return (
                      <tr key={u.id} className="hover:bg-[#3D4D55]/20">
                        <td className="py-3 px-4">
                          <p className="font-medium text-[#F5F0EC]">{u.full_name}</p>
                          <p className="text-xs text-[#A79E9C]">{u.email}</p>
                        </td>
                        <td className="py-3 px-4 text-xs text-[#D3C3B9]">
                          {u.badge_number || '—'} • {u.department || '—'}
                        </td>
                        <td className="py-3 px-4">
                          <select
                            value={u.role}
                            disabled={locked || isSelf}
                            onChange={(e) => handleRoleChange(u.id, e.target.value)}
                            className="rounded-md bg-[#161616] border border-[#D3C3B9]/18 px-2.5 py-1 text-xs text-[#F5F0EC] disabled:opacity-50"
                          >
                            {roles
                              .filter((r) => canManageAllUsers || r.name !== 'super_admin' || r.name === u.role)
                              .map((r) => (
                                <option key={r.id} value={r.name}>
                                  {r.display_name}
                                </option>
                              ))}
                          </select>
                        </td>
                        <td className="py-3 px-4">
                          <Badge tone={u.is_active ? 'success' : 'danger'}>
                            {u.is_active ? 'Active' : 'Disabled'}
                          </Badge>
                        </td>
                        <td className="py-3 px-4 text-xs text-[#A79E9C]">{formatDateTime(u.last_login_at)}</td>
                        <td className="py-3 px-4 text-right">
                          <Button
                            size="sm"
                            variant={u.is_active ? 'danger' : 'secondary'}
                            disabled={locked || isSelf}
                            onClick={() => setToggleTarget(u)}
                          >
                            {u.is_active ? 'Deactivate' : 'Activate'}
                          </Button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Card>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {roles.map((r) => (
              <Card key={r.id} className="p-4 space-y-2">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold text-[#F5F0EC]">{r.display_name}</h3>
                  <span className="font-mono text-[11px] text-[#B58863]">{r.name}</span>
                </div>
                <p className="text-xs text-[#A79E9C]">{r.description}</p>
                <div className="flex flex-wrap gap-1 pt-1">
                  {r.permissions.slice(0, 8).map((p) => (
                    <span key={p} className="text-[10px] font-mono bg-[#161616] border border-[#D3C3B9]/12 px-1.5 py-0.5 rounded text-[#D3C3B9]">
                      {p}
                    </span>
                  ))}
                  {r.permissions.length > 8 && (
                    <span className="text-[10px] text-[#A79E9C] px-1">+{r.permissions.length - 8} more</span>
                  )}
                </div>
              </Card>
            ))}
          </div>
        </div>
      )}

      {/* Tab 2: Overview & Storage */}
      {tab === 'overview' && stats && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
          <Card className="p-5 space-y-3">
            <h3 className="text-sm font-semibold text-[#F5F0EC]">Institutional Accounts &amp; Cases</h3>
            <div className="space-y-2 text-xs">
              <div className="flex justify-between"><span className="text-[#A79E9C]">Total Personnel</span><span className="font-mono">{stats.total_users} ({stats.active_users} active)</span></div>
              <div className="flex justify-between"><span className="text-[#A79E9C]">Total Investigations</span><span className="font-mono">{stats.total_investigations}</span></div>
              {Object.entries(stats.investigations_by_status).map(([k, v]) => (
                <div key={k} className="flex justify-between pl-3 text-[#D3C3B9]">
                  <span>{formatLabel(k)}</span><span className="font-mono">{v}</span>
                </div>
              ))}
            </div>
          </Card>

          <Card className="p-5 space-y-3">
            <h3 className="text-sm font-semibold text-[#F5F0EC]">Processing Pipeline Metrics</h3>
            <div className="space-y-2 text-xs">
              <div className="flex justify-between"><span className="text-[#A79E9C]">Total Evidence Images</span><span className="font-mono">{stats.total_images} ({stats.archived_images} archived)</span></div>
              <div className="flex justify-between"><span className="text-[#A79E9C]">Total Processing Jobs</span><span className="font-mono">{stats.total_jobs}</span></div>
              {Object.entries(stats.jobs_by_status).map(([k, v]) => (
                <div key={k} className="flex justify-between pl-3 text-[#D3C3B9]">
                  <span>{formatLabel(k)}</span><span className="font-mono">{v}</span>
                </div>
              ))}
            </div>
          </Card>

          <Card className="p-5 space-y-3">
            <h3 className="text-sm font-semibold text-[#F5F0EC]">Evidence Storage Breakdown</h3>
            <div className="space-y-2 text-xs">
              <div className="flex justify-between"><span className="text-[#A79E9C]">Immutable Originals</span><span className="font-mono">{formatBytes(stats.storage_originals_bytes)}</span></div>
              <div className="flex justify-between"><span className="text-[#A79E9C]">Processed Outputs</span><span className="font-mono">{formatBytes(stats.storage_processed_bytes)}</span></div>
              <div className="flex justify-between pt-2 border-t border-[#D3C3B9]/12 font-semibold text-[#F5F0EC]">
                <span>Total Allocated</span><span className="font-mono text-[#B58863]">{formatBytes(stats.storage_total_bytes)}</span>
              </div>
            </div>
          </Card>
        </div>
      )}

      {/* Tab 3: Audit Logs */}
      {tab === 'audit' && (
        <div className="space-y-4">
          <Card className="p-4 flex flex-wrap gap-3">
            <input
              type="text"
              value={auditFilterAction}
              onChange={(e) => setAuditFilterAction(e.target.value)}
              placeholder="Filter by action (e.g., AUTH_LOGIN, IMAGE_UPLOAD)"
              className="flex-1 min-w-[200px] rounded-lg bg-[#161616] border border-[#D3C3B9]/18 px-3 py-2 text-sm text-[#F5F0EC]"
            />
            <input
              type="text"
              value={auditFilterActor}
              onChange={(e) => setAuditFilterActor(e.target.value)}
              placeholder="Filter by actor email"
              className="flex-1 min-w-[200px] rounded-lg bg-[#161616] border border-[#D3C3B9]/18 px-3 py-2 text-sm text-[#F5F0EC]"
            />
            <Button size="sm" variant="secondary" onClick={loadAuditLogs}>
              Refresh
            </Button>
          </Card>

          <Card className="overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-[#D3C3B9]/12 bg-[#161616]/60 text-[11px] uppercase tracking-wider text-[#A79E9C]">
                    <th className="py-3 px-4">Timestamp</th>
                    <th className="py-3 px-4">Actor</th>
                    <th className="py-3 px-4">Action</th>
                    <th className="py-3 px-4">Entity</th>
                    <th className="py-3 px-4">IP Address</th>
                    <th className="py-3 px-4">Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#D3C3B9]/10 text-xs">
                  {auditLogs.map((log) => (
                    <tr key={log.id} className="hover:bg-[#3D4D55]/15">
                      <td className="py-2.5 px-4 text-[#A79E9C] whitespace-nowrap">{formatDateTime(log.created_at)}</td>
                      <td className="py-2.5 px-4 text-[#F5F0EC]">{log.actor_email || 'System'}</td>
                      <td className="py-2.5 px-4">
                        <Badge tone={statusTone(log.action.includes('FAIL') ? 'failed' : 'bronze')}>
                          {log.action}
                        </Badge>
                      </td>
                      <td className="py-2.5 px-4 font-mono text-[#D3C3B9]">
                        {log.entity_type} {log.entity_id ? `(${log.entity_id.slice(0, 8)})` : ''}
                      </td>
                      <td className="py-2.5 px-4 font-mono text-[#A79E9C]">{log.ip_address || '—'}</td>
                      <td className="py-2.5 px-4 font-mono text-[11px] text-[#A79E9C] max-w-xs truncate">
                        {JSON.stringify(log.details)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      )}

      {/* Tab 4: Application Settings */}
      {tab === 'settings' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <Card className="p-5 space-y-4">
            <h3 className="text-base font-semibold text-[#F5F0EC]">Institutional Policy Configuration</h3>
            <form onSubmit={handleSaveSettings} className="space-y-4">
              <label className="flex items-center justify-between rounded-lg bg-[#161616] border border-[#D3C3B9]/15 p-3 cursor-pointer">
                <div>
                  <span className="block text-sm font-medium text-[#F5F0EC]">Allow Self-Registration</span>
                  <span className="block text-xs text-[#A79E9C]">
                    When disabled (recommended), only administrators may provision accounts.
                  </span>
                </div>
                <input
                  type="checkbox"
                  checked={selfReg}
                  disabled={!canManageSettings}
                  onChange={(e) => setSelfReg(e.target.checked)}
                  className="h-4 w-4 accent-[#B58863]"
                />
              </label>

              <Input
                label="Max Upload File Size (MB)"
                type="number"
                min={1}
                max={200}
                value={maxUploadMb}
                disabled={!canManageSettings}
                onChange={(e) => setMaxUploadMb(Number(e.target.value))}
              />
              <Input
                label="Minimum Evidence Retention (Days)"
                type="number"
                min={30}
                max={3650}
                value={retentionDays}
                disabled={!canManageSettings}
                onChange={(e) => setRetentionDays(Number(e.target.value))}
              />

              {canManageSettings ? (
                <Button type="submit" loading={settingsSaving}>
                  Save Policy Settings
                </Button>
              ) : (
                <p className="text-xs text-[#A79E9C]">
                  Only a Super Administrator may modify global policy settings ({settingsList.length} keys loaded).
                </p>
              )}
            </form>
          </Card>

          <Card className="p-5 space-y-3">
            <h3 className="text-base font-semibold text-[#F5F0EC]">Image Processing Providers</h3>
            <p className="text-xs text-[#A79E9C]">
              Provider secrets are never stored in or exposed to the browser. External AI integrations require backend environment configuration.
            </p>
            <div className="space-y-2 pt-1">
              {providers.map((p) => (
                <div
                  key={p.id}
                  className="rounded-lg bg-[#161616] border border-[#D3C3B9]/12 p-3 flex items-center justify-between gap-3"
                >
                  <div>
                    <p className="text-xs font-semibold text-[#F5F0EC]">
                      {p.group_label} — {p.display_name}
                    </p>
                    <p className="text-[11px] text-[#A79E9C]">{p.description}</p>
                    {p.unavailable_reason && (
                      <p className="text-[10px] text-amber-300/90 mt-0.5">{p.unavailable_reason}</p>
                    )}
                  </div>
                  <Badge tone={p.active ? 'bronze' : p.configured ? 'success' : 'neutral'}>
                    {p.active ? 'Active' : p.configured ? 'Configured' : 'Not Configured'}
                  </Badge>
                </div>
              ))}
            </div>
          </Card>
        </div>
      )}

      {/* Create User Modal */}
      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title="Provision Personnel Account"
        subtitle="Create an authorized institutional account with explicit role permissions."
      >
        <form onSubmit={handleCreateUser} className="space-y-4">
          <Input
            label="Full Name"
            value={newUserForm.full_name}
            onChange={(e) => setNewUserForm({ ...newUserForm, full_name: e.target.value })}
            required
          />
          <Input
            label="Institutional Email"
            type="email"
            value={newUserForm.email}
            onChange={(e) => setNewUserForm({ ...newUserForm, email: e.target.value })}
            required
          />
          <Input
            label="Temporary Password (min 10 chars, mixed case + digit)"
            type="password"
            value={newUserForm.password}
            onChange={(e) => setNewUserForm({ ...newUserForm, password: e.target.value })}
            required
          />
          <Select
            label="Role"
            value={newUserForm.role_name}
            onChange={(e) => setNewUserForm({ ...newUserForm, role_name: e.target.value as RoleName })}
          >
            {roles
              .filter((r) => canManageAllUsers || r.name !== 'super_admin')
              .map((r) => (
                <option key={r.id} value={r.name}>{r.display_name}</option>
              ))}
          </Select>
          <div className="grid grid-cols-2 gap-3">
            <Input
              label="Badge Number"
              value={newUserForm.badge_number}
              onChange={(e) => setNewUserForm({ ...newUserForm, badge_number: e.target.value })}
            />
            <Input
              label="Department"
              value={newUserForm.department}
              onChange={(e) => setNewUserForm({ ...newUserForm, department: e.target.value })}
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="ghost" onClick={() => setCreateOpen(false)}>Cancel</Button>
            <Button type="submit" loading={creatingUser}>Create Account</Button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={Boolean(toggleTarget)}
        onClose={() => setToggleTarget(null)}
        onConfirm={handleConfirmToggleActive}
        title={toggleTarget?.is_active ? 'Deactivate Personnel Account?' : 'Reactivate Personnel Account?'}
        description={
          toggleTarget?.is_active
            ? `Deactivating ${toggleTarget.email} will immediately revoke active sessions and prevent login.`
            : `Reactivating ${toggleTarget?.email} restores workspace access according to their assigned role.`
        }
        confirmLabel={toggleTarget?.is_active ? 'Deactivate' : 'Activate'}
        danger={Boolean(toggleTarget?.is_active)}
        loading={toggling}
      />
    </div>
  );
};
