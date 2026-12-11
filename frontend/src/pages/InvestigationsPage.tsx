import React, { useCallback, useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { FolderKanban, Plus, Search } from 'lucide-react';
import { apiRequest, ApiError } from '../api/client';
import { useToast } from '../contexts/ToastContext';
import type {
  AssignableOfficer,
  Investigation,
  InvestigationCategory,
  InvestigationDetail,
  InvestigationPriority,
  InvestigationStatus,
} from '../types';
import { Badge, statusTone } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { Input, Select, Textarea } from '../components/ui/FormFields';
import { EmptyState, Modal } from '../components/ui/Modal';
import { formatDateOnly, formatLabel } from '../utils/format';

const CATEGORIES: InvestigationCategory[] = [
  'theft',
  'unauthorized_access',
  'property_damage',
  'suspicious_activity',
  'lost_property',
  'other',
];

const STATUSES: InvestigationStatus[] = ['open', 'under_review', 'pending', 'resolved', 'closed'];
const PRIORITIES: InvestigationPriority[] = ['low', 'medium', 'high', 'critical'];

export const InvestigationsPage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const { notify } = useToast();

  const [items, setItems] = useState<Investigation[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [sortBy, setSortBy] = useState('updated_at');

  const [createOpen, setCreateOpen] = useState(searchParams.get('new') === '1');
  const [officers, setOfficers] = useState<AssignableOfficer[]>([]);
  const [creating, setCreating] = useState(false);

  const [form, setForm] = useState({
    title: '',
    description: '',
    incident_date: new Date().toISOString().slice(0, 16),
    incident_location: '',
    category: 'suspicious_activity' as InvestigationCategory,
    priority: 'medium' as InvestigationPriority,
    status: 'open' as InvestigationStatus,
    assigned_officer_id: '',
    initial_note: '',
  });

  const fetchInvestigations = useCallback(async () => {
    setLoading(true);
    const qs = new URLSearchParams();
    if (search.trim()) qs.set('search', search.trim());
    if (statusFilter) qs.set('status', statusFilter);
    if (categoryFilter) qs.set('category', categoryFilter);
    if (dateFrom) qs.set('date_from', new Date(dateFrom).toISOString());
    if (dateTo) qs.set('date_to', new Date(`${dateTo}T23:59:59`).toISOString());
    qs.set('sort_by', sortBy);
    qs.set('sort_dir', 'desc');

    try {
      const res = await apiRequest<{ items: Investigation[]; total: number }>(`/investigations?${qs.toString()}`);
      setItems(res.items);
    } catch (err) {
      notify('Load error', err instanceof Error ? err.message : 'Unable to load investigations', 'error');
    } finally {
      setLoading(false);
    }
  }, [search, statusFilter, categoryFilter, dateFrom, dateTo, sortBy, notify]);

  useEffect(() => {
    fetchInvestigations();
  }, [fetchInvestigations]);

  useEffect(() => {
    apiRequest<AssignableOfficer[]>('/investigations/assignable-officers')
      .then(setOfficers)
      .catch(() => {});
  }, []);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreating(true);
    try {
      await apiRequest<InvestigationDetail>('/investigations', {
        method: 'POST',
        body: JSON.stringify({
          title: form.title,
          description: form.description,
          incident_date: new Date(form.incident_date).toISOString(),
          incident_location: form.incident_location,
          category: form.category,
          priority: form.priority,
          status: form.status,
          assigned_officer_id: form.assigned_officer_id || null,
          initial_note: form.initial_note || null,
        }),
      });
      notify('Investigation created', 'Case record registered and logged.', 'success');
      setCreateOpen(false);
      setSearchParams({});
      setForm({
        title: '',
        description: '',
        incident_date: new Date().toISOString().slice(0, 16),
        incident_location: '',
        category: 'suspicious_activity',
        priority: 'medium',
        status: 'open',
        assigned_officer_id: '',
        initial_note: '',
      });
      fetchInvestigations();
    } catch (err) {
      notify('Creation failed', err instanceof ApiError ? err.message : 'Error creating case', 'error');
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-[#F5F0EC]">Investigation Records</h1>
          <p className="text-sm text-[#A79E9C] mt-1">
            Restricted institutional case records, attached CCTV evidence, and operational notes.
          </p>
        </div>
        <Button icon={<Plus className="h-4 w-4" />} onClick={() => setCreateOpen(true)}>
          New Investigation
        </Button>
      </div>

      {/* Filters */}
      <Card className="p-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3">
          <div className="lg:col-span-2 relative">
            <Search className="h-4 w-4 text-[#A79E9C] absolute left-3 top-2.5" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search case ID, title, location…"
              className="w-full rounded-lg bg-[#161616] border border-[#D3C3B9]/18 pl-9 pr-3 py-2 text-sm text-[#F5F0EC] placeholder-[#A79E9C]/60 focus:outline-none focus:border-[#B58863]"
            />
          </div>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg bg-[#161616] border border-[#D3C3B9]/18 px-3 py-2 text-sm text-[#F5F0EC]"
          >
            <option value="">All Statuses</option>
            {STATUSES.map((s) => (
              <option key={s} value={s}>{formatLabel(s)}</option>
            ))}
          </select>
          <select
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="rounded-lg bg-[#161616] border border-[#D3C3B9]/18 px-3 py-2 text-sm text-[#F5F0EC]"
          >
            <option value="">All Categories</option>
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>{formatLabel(c)}</option>
            ))}
          </select>
          <input
            type="date"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            className="rounded-lg bg-[#161616] border border-[#D3C3B9]/18 px-3 py-2 text-sm text-[#F5F0EC]"
            title="Incident date from"
          />
          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
            className="rounded-lg bg-[#161616] border border-[#D3C3B9]/18 px-3 py-2 text-sm text-[#F5F0EC]"
          >
            <option value="updated_at">Sort: Recently Updated</option>
            <option value="incident_date">Sort: Incident Date</option>
            <option value="case_number">Sort: Case ID</option>
            <option value="priority">Sort: Priority</option>
            <option value="status">Sort: Status</option>
          </select>
        </div>
        {(dateFrom || dateTo || statusFilter || categoryFilter || search) && (
          <div className="mt-3 flex items-center justify-between text-xs text-[#A79E9C]">
            <span>Showing {items.length} matching case(s)</span>
            <button
              type="button"
              onClick={() => {
                setSearch('');
                setStatusFilter('');
                setCategoryFilter('');
                setDateFrom('');
                setDateTo('');
              }}
              className="text-[#B58863] hover:underline cursor-pointer"
            >
              Clear filters
            </button>
          </div>
        )}
      </Card>

      {/* Table */}
      <Card className="overflow-hidden">
        {loading ? (
          <div className="p-8 text-center text-sm text-[#A79E9C]">Loading investigations…</div>
        ) : items.length === 0 ? (
          <div className="p-6">
            <EmptyState
              icon={<FolderKanban className="h-5 w-5" />}
              title="No Investigations Found"
              description="Create a new investigation or adjust your search and filter criteria."
              action={
                <Button size="sm" onClick={() => setCreateOpen(true)}>
                  New Investigation
                </Button>
              }
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-[#D3C3B9]/12 bg-[#161616]/60 text-[11px] uppercase tracking-wider text-[#A79E9C]">
                  <th className="py-3 px-4">Case ID</th>
                  <th className="py-3 px-4">Incident Title &amp; Location</th>
                  <th className="py-3 px-4">Category</th>
                  <th className="py-3 px-4">Priority</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4">Incident Date</th>
                  <th className="py-3 px-4">Assigned Officer</th>
                  <th className="py-3 px-4 text-right">Evidence</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#D3C3B9]/10 text-sm">
                {items.map((inv) => (
                  <tr key={inv.id} className="hover:bg-[#3D4D55]/20 transition-colors">
                    <td className="py-3 px-4 font-mono text-xs text-[#B58863] whitespace-nowrap">
                      <Link to={`/investigations/${inv.id}`} className="hover:underline">
                        {inv.case_number}
                      </Link>
                    </td>
                    <td className="py-3 px-4 min-w-[220px]">
                      <Link to={`/investigations/${inv.id}`} className="font-medium text-[#F5F0EC] hover:text-[#B58863]">
                        {inv.title}
                      </Link>
                      <p className="text-xs text-[#A79E9C] truncate max-w-xs">{inv.incident_location}</p>
                    </td>
                    <td className="py-3 px-4 text-xs text-[#D3C3B9] whitespace-nowrap">
                      {formatLabel(inv.category)}
                    </td>
                    <td className="py-3 px-4 whitespace-nowrap">
                      <Badge tone={statusTone(inv.priority)}>{formatLabel(inv.priority)}</Badge>
                    </td>
                    <td className="py-3 px-4 whitespace-nowrap">
                      <Badge tone={statusTone(inv.status)}>{formatLabel(inv.status)}</Badge>
                    </td>
                    <td className="py-3 px-4 text-xs text-[#A79E9C] whitespace-nowrap">
                      {formatDateOnly(inv.incident_date)}
                    </td>
                    <td className="py-3 px-4 text-xs text-[#D3C3B9] whitespace-nowrap">
                      {inv.assigned_officer_name || 'Unassigned'}
                    </td>
                    <td className="py-3 px-4 text-right font-mono text-xs text-[#F5F0EC]">
                      {inv.image_count}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Create Modal */}
      <Modal
        open={createOpen}
        onClose={() => {
          setCreateOpen(false);
          setSearchParams({});
        }}
        title="Create Investigation Record"
        subtitle="Case number will be automatically assigned upon submission."
        maxWidthClass="max-w-2xl"
      >
        <form onSubmit={handleCreate} className="space-y-4">
          <Input
            label="Incident Title"
            value={form.title}
            onChange={(e) => setForm({ ...form, title: e.target.value })}
            placeholder="e.g., Unattended Access at Engineering Lab B"
            required
          />
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Input
              label="Incident Date & Time"
              type="datetime-local"
              value={form.incident_date}
              onChange={(e) => setForm({ ...form, incident_date: e.target.value })}
              required
            />
            <Input
              label="Incident Location"
              value={form.incident_location}
              onChange={(e) => setForm({ ...form, incident_location: e.target.value })}
              placeholder="e.g., Science Building North Corridor"
              required
            />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <Select
              label="Category"
              value={form.category}
              onChange={(e) => setForm({ ...form, category: e.target.value as InvestigationCategory })}
            >
              {CATEGORIES.map((c) => (
                <option key={c} value={c}>{formatLabel(c)}</option>
              ))}
            </Select>
            <Select
              label="Priority"
              value={form.priority}
              onChange={(e) => setForm({ ...form, priority: e.target.value as InvestigationPriority })}
            >
              {PRIORITIES.map((p) => (
                <option key={p} value={p}>{formatLabel(p)}</option>
              ))}
            </Select>
            <Select
              label="Assigned Officer"
              value={form.assigned_officer_id}
              onChange={(e) => setForm({ ...form, assigned_officer_id: e.target.value })}
            >
              <option value="">Unassigned</option>
              {officers.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.full_name} ({o.role})
                </option>
              ))}
            </Select>
          </div>
          <Textarea
            label="Incident Description"
            rows={3}
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
            placeholder="Factual summary of observed incident and CCTV camera sources…"
            required
          />
          <Textarea
            label="Initial Internal Note (Optional)"
            rows={2}
            value={form.initial_note}
            onChange={(e) => setForm({ ...form, initial_note: e.target.value })}
          />
          <div className="flex justify-end gap-3 pt-2">
            <Button type="button" variant="ghost" onClick={() => setCreateOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={creating}>
              Create Investigation
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
