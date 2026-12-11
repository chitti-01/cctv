import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Download, History } from 'lucide-react';
import { apiRequest, downloadProtectedFile } from '../api/client';
import { useToast } from '../contexts/ToastContext';
import type { ProcessingHistoryEntry } from '../types';
import { Badge, statusTone } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { EmptyState } from '../components/ui/Modal';
import { formatBytes, formatDateTime, formatDurationMs, formatLabel } from '../utils/format';

export const HistoryPage: React.FC = () => {
  const { notify } = useToast();
  const [entries, setEntries] = useState<ProcessingHistoryEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState('');
  const [methodFilter, setMethodFilter] = useState('');
  const [providerFilter, setProviderFilter] = useState('');

  const loadHistory = useCallback(async () => {
    setLoading(true);
    const qs = new URLSearchParams();
    if (statusFilter) qs.set('status', statusFilter);
    if (methodFilter) qs.set('processing_method', methodFilter);
    if (providerFilter) qs.set('provider_name', providerFilter);
    try {
      const data = await apiRequest<ProcessingHistoryEntry[]>(`/processing/history?${qs.toString()}`);
      setEntries(data);
    } catch (err) {
      notify('Load error', err instanceof Error ? err.message : 'Unable to load processing history', 'error');
    } finally {
      setLoading(false);
    }
  }, [statusFilter, methodFilter, providerFilter, notify]);

  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-[#F5F0EC]">Processing &amp; Benchmark History</h1>
        <p className="text-sm text-[#A79E9C] mt-1">
          Immutable log of every enhancement run across local and external AI models, including upload, inference, download latencies, dimensions, and error diagnostics.
        </p>
      </div>

      <Card className="p-4 flex flex-wrap gap-3">
        <select
          value={providerFilter}
          onChange={(e) => setProviderFilter(e.target.value)}
          className="rounded-lg bg-[#161616] border border-[#D3C3B9]/18 px-3 py-2 text-sm text-[#F5F0EC]"
        >
          <option value="">All Providers</option>
          <option value="local">Local</option>
          <option value="nvidia">NVIDIA NIM</option>
          <option value="stability">Stability AI</option>
          <option value="replicate">Replicate</option>
        </select>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg bg-[#161616] border border-[#D3C3B9]/18 px-3 py-2 text-sm text-[#F5F0EC]"
        >
          <option value="">All Statuses</option>
          <option value="completed">Completed</option>
          <option value="failed">Failed</option>
          <option value="cancelled">Cancelled</option>
        </select>
        <select
          value={methodFilter}
          onChange={(e) => setMethodFilter(e.target.value)}
          className="rounded-lg bg-[#161616] border border-[#D3C3B9]/18 px-3 py-2 text-sm text-[#F5F0EC]"
        >
          <option value="">All Methods</option>
          <option value="conventional">Conventional (Restored)</option>
          <option value="ai_enhanced">AI-Enhanced (Generative)</option>
        </select>
      </Card>

      <Card className="overflow-hidden">
        {loading ? (
          <div className="p-8 text-center text-sm text-[#A79E9C]">Loading processing history…</div>
        ) : entries.length === 0 ? (
          <div className="p-6">
            <EmptyState
              icon={<History className="h-5 w-5" />}
              title="No Processing History Entries"
              description="Each enhancement job executed in the Studio records benchmark telemetry and lineage here."
              action={
                <Link to="/studio">
                  <Button size="sm">Open Enhancement Studio</Button>
                </Link>
              }
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-[#D3C3B9]/12 bg-[#161616]/60 text-[11px] uppercase tracking-wider text-[#A79E9C]">
                  <th className="py-3 px-4">Date</th>
                  <th className="py-3 px-4">Source Image</th>
                  <th className="py-3 px-4">Provider &amp; Model</th>
                  <th className="py-3 px-4">Dimensions &amp; Size</th>
                  <th className="py-3 px-4">Latency Breakdown</th>
                  <th className="py-3 px-4">Status / HTTP</th>
                  <th className="py-3 px-4">Cost</th>
                  <th className="py-3 px-4 text-right">Output</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#D3C3B9]/10 text-xs">
                {entries.map((entry) => (
                  <tr key={entry.id} className="hover:bg-[#3D4D55]/20 align-top">
                    <td className="py-3 px-4 text-[#A79E9C] whitespace-nowrap">
                      {formatDateTime(entry.recorded_at)}
                    </td>
                    <td className="py-3 px-4">
                      <span className="font-medium text-[#F5F0EC] block">{entry.image_filename || entry.image_id}</span>
                      <span className="font-mono text-[10px] text-[#A79E9C]">Job {entry.job_id.slice(0, 8)}</span>
                    </td>
                    <td className="py-3 px-4">
                      <Badge tone={entry.processing_method === 'ai_enhanced' ? 'bronze' : 'info'}>
                        {entry.provider_name || 'local'}
                      </Badge>
                      <span className="block font-medium text-[#F5F0EC] mt-1">{entry.model_name}</span>
                      <span className="block text-[10px] font-mono text-[#A79E9C]">v{entry.model_version}</span>
                    </td>
                    <td className="py-3 px-4 font-mono text-[11px] text-[#D3C3B9] whitespace-nowrap">
                      {entry.input_width && entry.input_height ? `${entry.input_width}×${entry.input_height}` : '—'}
                      {' → '}
                      {entry.output_width && entry.output_height ? `${entry.output_width}×${entry.output_height}` : '—'}
                      <span className="block text-[10px] text-[#A79E9C]">
                        {formatBytes(entry.input_file_size_bytes)} → {formatBytes(entry.output_file_size_bytes)}
                      </span>
                    </td>
                    <td className="py-3 px-4 font-mono text-[11px] text-[#D3C3B9] whitespace-nowrap">
                      <span>Total: {formatDurationMs(entry.processing_duration_ms ?? entry.duration_ms)}</span>
                      <span className="block text-[10px] text-[#A79E9C]">
                        Up: {entry.upload_duration_ms != null ? formatDurationMs(entry.upload_duration_ms) : '—'} •
                        Inf: {entry.provider_duration_ms != null ? formatDurationMs(entry.provider_duration_ms) : 'N/A'} •
                        Dl: {entry.download_duration_ms != null ? formatDurationMs(entry.download_duration_ms) : '—'}
                      </span>
                    </td>
                    <td className="py-3 px-4">
                      <div className="flex items-center gap-1.5">
                        <Badge tone={statusTone(entry.status)}>{formatLabel(entry.status)}</Badge>
                        {entry.http_status && (
                          <span className="font-mono text-[10px] text-[#A79E9C]">HTTP {entry.http_status}</span>
                        )}
                      </div>
                      {(entry.error_category || entry.error_details) && (
                        <p className="text-[10px] text-rose-300 mt-1 max-w-xs truncate" title={entry.error_details || ''}>
                          {entry.error_category}: {entry.error_details}
                        </p>
                      )}
                    </td>
                    <td className="py-3 px-4 font-mono text-[11px] text-[#A79E9C]">
                      {entry.cost_estimate != null ? `$${entry.cost_estimate.toFixed(4)}` : 'Unavailable'}
                    </td>
                    <td className="py-3 px-4 text-right whitespace-nowrap space-x-2">
                      {entry.status === 'completed' && (
                        <>
                          <Link
                            to={`/studio?imageId=${entry.image_id}&jobId=${entry.job_id}`}
                            className="text-[#B58863] hover:underline font-medium"
                          >
                            Compare
                          </Link>
                          <Button
                            size="sm"
                            variant="ghost"
                            icon={<Download className="h-3.5 w-3.5" />}
                            onClick={() =>
                              downloadProtectedFile(
                                `/processing/jobs/${entry.job_id}/output?download=true`,
                                `processed_${entry.job_id.slice(0, 8)}.png`
                              )
                            }
                          />
                        </>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
};
