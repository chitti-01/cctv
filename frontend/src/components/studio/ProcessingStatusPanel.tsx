import React from 'react';
import { AlertTriangle, CheckCircle2, Clock, RotateCcw, XCircle } from 'lucide-react';
import type { ProcessingJob } from '../../types';
import { formatBytes, formatDurationMs, formatLabel } from '../../utils/format';
import { Badge, statusTone } from '../ui/Badge';
import { Button } from '../ui/Button';

interface ProcessingStatusPanelProps {
  job: ProcessingJob | null;
  onCancel: (jobId: string) => void;
  onRetry: (jobId: string) => void;
}

export const ProcessingStatusPanel: React.FC<ProcessingStatusPanelProps> = ({
  job,
  onCancel,
  onRetry,
}) => {
  if (!job) return null;

  const isRunning = job.status === 'queued' || job.status === 'processing';
  const canRetry = job.status === 'failed' || job.status === 'cancelled';
  const hasRealPercent = typeof job.progress_percent === 'number';

  return (
    <div className="rounded-xl bg-[#1E2326] border border-[#D3C3B9]/15 p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Badge tone={statusTone(job.status)}>{formatLabel(job.status)}</Badge>
          <span className="text-xs font-medium text-[#F5F0EC]">
            {job.progress_stage || formatLabel(job.status)}
          </span>
        </div>
        <div className="flex items-center gap-3 text-xs text-[#A79E9C]">
          {isRunning && job.estimated_seconds && (
            <span className="flex items-center gap-1">
              <Clock className="h-3.5 w-3.5 text-[#B58863]" />
              Est. ~{job.estimated_seconds}s
            </span>
          )}
          {(job.processing_duration_ms ?? job.duration_ms) && (
            <span className="flex items-center gap-1 text-emerald-300">
              <CheckCircle2 className="h-3.5 w-3.5" />
              Total: {formatDurationMs(job.processing_duration_ms ?? job.duration_ms)}
            </span>
          )}
        </div>
      </div>

      {/* Only show measurable progress bar when real percentage is available; otherwise indeterminate pulse */}
      <div className="h-2 w-full rounded-full bg-[#161616] overflow-hidden">
        {isRunning && !hasRealPercent ? (
          <div className="h-full w-1/3 bg-[#B58863] animate-pulse rounded-full" />
        ) : (
          <div
            className={`h-full transition-all duration-300 ${
              job.status === 'failed'
                ? 'bg-rose-500'
                : job.status === 'cancelled'
                ? 'bg-amber-500'
                : 'bg-[#B58863]'
            }`}
            style={{ width: `${job.progress_percent ?? (job.status === 'completed' ? 100 : 0)}%` }}
          />
        )}
      </div>

      {/* Benchmark Telemetry */}
      {(job.status === 'completed' || job.status === 'failed') && (
        <div className="space-y-2 rounded-lg bg-[#161616]/75 border border-[#D3C3B9]/10 p-2.5 text-[11px]">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
            <div>
              <span className="text-[#A79E9C] block">Upload</span>
              <span className="font-mono text-[#F5F0EC]">
                {job.upload_duration_ms != null ? formatDurationMs(job.upload_duration_ms) : '—'}
              </span>
            </div>
            <div>
              <span className="text-[#A79E9C] block">Provider Inference</span>
              <span className="font-mono text-[#F5F0EC]">
                {job.provider_duration_ms != null ? formatDurationMs(job.provider_duration_ms) : 'Unavailable'}
              </span>
            </div>
            <div>
              <span className="text-[#A79E9C] block">Download</span>
              <span className="font-mono text-[#F5F0EC]">
                {job.download_duration_ms != null ? formatDurationMs(job.download_duration_ms) : '—'}
              </span>
            </div>
            <div>
              <span className="text-[#A79E9C] block">HTTP / Cost</span>
              <span className="font-mono text-[#F5F0EC]">
                {job.http_status ?? 'Local'} •{' '}
                {job.cost_estimate === 0
                  ? '$0.0000 (Free)'
                  : job.cost_estimate != null
                  ? `$${job.cost_estimate.toFixed(4)}`
                  : 'N/A'}
              </span>
            </div>
          </div>
          {(job.output_width || job.output_file_size_bytes) && (
            <div className="pt-2 border-t border-[#D3C3B9]/10 flex flex-wrap items-center justify-between gap-2 text-[11px]">
              <span className="font-mono text-[#A79E9C]">
                Dimensions:{' '}
                <strong className="text-[#F5F0EC]">
                  {job.input_width && job.input_height ? `${job.input_width}×${job.input_height}` : '—'}
                  {' → '}
                  {job.output_width && job.output_height ? `${job.output_width}×${job.output_height}` : '—'}
                </strong>
              </span>
              <span className="font-mono text-[#A79E9C]">
                Size:{' '}
                <strong className="text-[#F5F0EC]">
                  {formatBytes(job.input_file_size_bytes)} → {formatBytes(job.output_file_size_bytes)}
                </strong>
              </span>
            </div>
          )}
          {job.provider_input_downscaled && job.provider_input_width && job.provider_input_height && (
            <div className="pt-1.5 text-[11px] font-mono text-[#D3C3B9]/90">
              Provider input resized: {job.original_width || job.input_width}×{job.original_height || job.input_height}
              {' → '}
              <strong className="text-[#B58863]">
                {job.provider_input_width}×{job.provider_input_height}
              </strong>{' '}
              (original preserved)
            </div>
          )}
        </div>
      )}

      {job.error_message && (
        <div className="flex items-start gap-2 rounded-lg bg-rose-950/40 border border-rose-500/30 p-2.5 text-xs text-rose-200">
          <AlertTriangle className="h-4 w-4 shrink-0 text-rose-400 mt-0.5" />
          <div className="min-w-0">
            <span className="font-semibold uppercase text-[10px] tracking-wider text-rose-300 block">
              {job.error_category || 'provider_error'} {job.http_status ? `(HTTP ${job.http_status})` : ''}
            </span>
            <span className="break-words">{job.error_message}</span>
          </div>
        </div>
      )}

      <div className="flex items-center justify-between gap-2 pt-1">
        <span className="text-[11px] font-mono text-[#A79E9C] truncate">
          Job {job.id.slice(0, 8)} • {job.provider_name || 'local'} / {job.model_name}
        </span>
        <div className="flex items-center gap-2 shrink-0">
          {isRunning && (
            <Button size="sm" variant="danger" icon={<XCircle className="h-3.5 w-3.5" />} onClick={() => onCancel(job.id)}>
              Cancel
            </Button>
          )}
          {canRetry && (
            <Button size="sm" variant="secondary" icon={<RotateCcw className="h-3.5 w-3.5" />} onClick={() => onRetry(job.id)}>
              Retry Processing
            </Button>
          )}
        </div>
      </div>
    </div>
  );
};
