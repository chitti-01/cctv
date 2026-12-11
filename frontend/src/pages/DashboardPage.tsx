import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock,
  FolderKanban,
  HardDrive,
  Images,
  Plus,
  Upload,
} from 'lucide-react';
import { apiRequest } from '../api/client';
import type { DashboardSummary } from '../types';
import { Badge, statusTone } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { EmptyState } from '../components/ui/Modal';
import { formatBytes, formatDateOnly, formatDateTime, formatDurationMs, formatLabel } from '../utils/format';

export const DashboardPage: React.FC = () => {
  const navigate = useNavigate();
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiRequest<DashboardSummary>('/dashboard/summary')
      .then(setSummary)
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load dashboard metrics.'))
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <div className="space-y-6">
        <div className="h-8 w-56 rounded-lg bg-[#1E2326] animate-pulse" />
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
          {Array.from({ length: 6 }).map((_, idx) => (
            <div key={idx} className="h-28 rounded-xl bg-[#1E2326] animate-pulse" />
          ))}
        </div>
      </div>
    );
  }

  if (error || !summary) {
    return (
      <Card className="p-6 border-rose-500/30">
        <p className="text-sm text-rose-300">{error || 'Unable to load dashboard summary.'}</p>
      </Card>
    );
  }

  const kpis = [
    {
      label: 'Total Investigations',
      value: summary.total_investigations,
      icon: FolderKanban,
      accent: 'text-[#B58863]',
    },
    {
      label: 'Uploaded Images',
      value: summary.total_images,
      icon: Images,
      accent: 'text-[#D3C3B9]',
    },
    {
      label: 'Processed Images',
      value: summary.total_processed_images,
      icon: CheckCircle2,
      accent: 'text-emerald-400',
    },
    {
      label: 'Pending Jobs',
      value: summary.pending_jobs,
      icon: Clock,
      accent: 'text-sky-400',
    },
    {
      label: 'Failed Jobs',
      value: summary.failed_jobs,
      icon: AlertTriangle,
      accent: summary.failed_jobs > 0 ? 'text-rose-400' : 'text-[#A79E9C]',
    },
    {
      label: 'Storage Usage',
      value: formatBytes(summary.storage_usage_bytes),
      icon: HardDrive,
      accent: 'text-[#B58863]',
    },
  ];

  const origPct =
    summary.storage_usage_bytes > 0
      ? Math.round((summary.storage_originals_bytes / summary.storage_usage_bytes) * 100)
      : 0;

  return (
    <div className="space-y-7">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-[#F5F0EC]">Security Operations Dashboard</h1>
          <p className="text-sm text-[#A79E9C] mt-1">
            Live institutional overview of evidence intake, enhancement jobs, and active investigations.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Button
            variant="secondary"
            icon={<Plus className="h-4 w-4" />}
            onClick={() => navigate('/investigations?new=1')}
          >
            New Investigation
          </Button>
          <Button icon={<Upload className="h-4 w-4" />} onClick={() => navigate('/studio')}>
            Quick Upload
          </Button>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
        {kpis.map((item) => {
          const Icon = item.icon;
          return (
            <Card key={item.label} className="p-4 flex flex-col justify-between">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-[#A79E9C]">{item.label}</span>
                <Icon className={`h-4 w-4 ${item.accent}`} />
              </div>
              <div className="mt-3 text-2xl font-bold font-heading text-[#F5F0EC]">{item.value}</div>
            </Card>
          );
        })}
      </div>

      {/* Processing Status & Storage Split */}
      <Card className="p-5">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="space-y-1">
            <h2 className="text-sm font-semibold text-[#F5F0EC] flex items-center gap-2">
              <HardDrive className="h-4 w-4 text-[#B58863]" />
              Evidence Storage Allocation
            </h2>
            <p className="text-xs text-[#A79E9C]">
              Originals are stored immutably ({formatBytes(summary.storage_originals_bytes)}) separately from
              processed derivatives ({formatBytes(summary.storage_processed_bytes)}).
            </p>
          </div>
          <div className="w-full md:w-80 space-y-1.5">
            <div className="h-2.5 w-full rounded-full bg-[#3D4D55]/40 overflow-hidden flex">
              <div className="h-full bg-[#B58863]" style={{ width: `${origPct}%` }} />
              <div
                className="h-full bg-[#D3C3B9]"
                style={{ width: `${summary.storage_usage_bytes > 0 ? 100 - origPct : 0}%` }}
              />
            </div>
            <div className="flex justify-between text-[11px] text-[#A79E9C]">
              <span>Originals: {formatBytes(summary.storage_originals_bytes)}</span>
              <span>Processed: {formatBytes(summary.storage_processed_bytes)}</span>
            </div>
          </div>
        </div>
      </Card>

      {/* Main Two-Column Section */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Recent Investigations */}
        <Card className="p-5 flex flex-col">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-base font-semibold text-[#F5F0EC]">Recent Investigations</h2>
            <Link to="/investigations" className="text-xs font-medium text-[#B58863] hover:underline">
              View all cases
            </Link>
          </div>
          {summary.recent_investigations.length === 0 ? (
            <EmptyState
              icon={<FolderKanban className="h-5 w-5" />}
              title="No Investigations Recorded"
              description="Create an investigation record to organize CCTV screenshots, notes, and chain-of-custody actions."
              action={
                <Button size="sm" onClick={() => navigate('/investigations?new=1')}>
                  Create Investigation
                </Button>
              }
            />
          ) : (
            <div className="divide-y divide-[#D3C3B9]/10">
              {summary.recent_investigations.map((inv) => (
                <Link
                  key={inv.id}
                  to={`/investigations/${inv.id}`}
                  className="block py-3 hover:bg-[#3D4D55]/20 -mx-2 px-2 rounded-lg transition-colors"
                >
                  <div className="flex items-center justify-between gap-3">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs text-[#B58863]">{inv.case_number}</span>
                        <Badge tone={statusTone(inv.status)}>{formatLabel(inv.status)}</Badge>
                        <Badge tone={statusTone(inv.priority)}>{formatLabel(inv.priority)}</Badge>
                      </div>
                      <p className="text-sm font-medium text-[#F5F0EC] truncate mt-1">{inv.title}</p>
                      <p className="text-xs text-[#A79E9C] truncate">
                        {inv.incident_location} • {formatDateOnly(inv.incident_date)} • {inv.image_count} image(s)
                      </p>
                    </div>
                  </div>
                </Link>
              ))}
            </div>
          )}
        </Card>

        {/* Recent Processing Activity */}
        <Card className="p-5 flex flex-col">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-base font-semibold text-[#F5F0EC]">Recent Processing Activity</h2>
            <Link to="/history" className="text-xs font-medium text-[#B58863] hover:underline">
              Full history
            </Link>
          </div>
          {summary.recent_processing_activity.length === 0 ? (
            <EmptyState
              icon={<Activity className="h-5 w-5" />}
              title="No Processing Jobs Yet"
              description="Upload a CCTV screenshot in the Enhancement Studio to run conventional sharpening, denoising, and upscaling."
              action={
                <Button size="sm" onClick={() => navigate('/studio')}>
                  Open Enhancement Studio
                </Button>
              }
            />
          ) : (
            <div className="divide-y divide-[#D3C3B9]/10">
              {summary.recent_processing_activity.map((job) => (
                <div key={job.id} className="py-3 flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-[#F5F0EC] truncate">{job.image_filename}</p>
                    <p className="text-xs text-[#A79E9C] mt-0.5">
                      {job.processing_method === 'ai_enhanced' ? 'AI-Enhanced' : 'Image-Processed'} •{' '}
                      {formatDateTime(job.created_at)}
                      {job.duration_ms ? ` • ${formatDurationMs(job.duration_ms)}` : ''}
                    </p>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <Badge tone={statusTone(job.status)}>{formatLabel(job.status)}</Badge>
                    {job.status === 'completed' && (
                      <Link
                        to={`/studio?imageId=${job.image_id}&jobId=${job.id}`}
                        className="text-xs text-[#B58863] hover:underline"
                      >
                        Compare
                      </Link>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
};
