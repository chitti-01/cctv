import React, { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { CheckCircle2, ImagePlus, Layers, ShieldCheck } from 'lucide-react';
import { apiRequest, ApiError } from '../api/client';
import { useToast } from '../contexts/ToastContext';
import type {
  ActiveProviderResponse,
  ImageAsset,
  ImageVerifyResult,
  Investigation,
  ProcessingJob,
  ProcessingParameters,
  ProviderInfo,
} from '../types';
import { ComparisonViewer } from '../components/studio/ComparisonViewer';
import { EnhancementControls } from '../components/studio/EnhancementControls';
import { ImageQueueCard } from '../components/studio/ImageQueueCard';
import { ProcessingStatusPanel } from '../components/studio/ProcessingStatusPanel';
import { UploadDropzone } from '../components/studio/UploadDropzone';
import { Badge, statusTone } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { Select, Textarea } from '../components/ui/FormFields';
import { EmptyState, Modal } from '../components/ui/Modal';
import { formatBytes, formatDateTime, formatDurationMs, formatLabel } from '../utils/format';

const DEFAULT_PARAMS: ProcessingParameters = {
  upscale_factor: 2,
  auto_enhance: false,
  sharpen: 0.35,
  denoise: 0.25,
  deblur: 0.2,
  contrast: 0.1,
  brightness: 0.0,
  restoration: false,
  prompt: '',
  creativity: 0.2,
  seed: 0,
  face_enhance: false,
};

export const StudioPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const { notify } = useToast();

  const [images, setImages] = useState<ImageAsset[]>([]);
  const [selectedImageId, setSelectedImageId] = useState<string | null>(searchParams.get('imageId'));
  const [providers, setProviders] = useState<ProviderInfo[]>([]);
  const [switchingProvider, setSwitchingProvider] = useState(false);
  const [params, setParams] = useState<ProcessingParameters>(DEFAULT_PARAMS);

  const [imageJobs, setImageJobs] = useState<ProcessingJob[]>([]);
  const [activeJob, setActiveJob] = useState<ProcessingJob | null>(null);
  const [submittingJob, setSubmittingJob] = useState(false);
  const [verifyResult, setVerifyResult] = useState<ImageVerifyResult | null>(null);

  const [attachModalOpen, setAttachModalOpen] = useState(false);
  const [investigations, setInvestigations] = useState<Investigation[]>([]);
  const [attachCaseId, setAttachCaseId] = useState('');
  const [attachNotes, setAttachNotes] = useState('');
  const [attaching, setAttaching] = useState(false);

  const selectedImage = images.find((i) => i.id === selectedImageId) || null;
  const activeProvider = providers.find((p) => p.active) || null;

  const loadImages = useCallback(async () => {
    try {
      const res = await apiRequest<{ items: ImageAsset[]; total: number }>('/images?archived=false&limit=100');
      setImages(res.items);
      setSelectedImageId((prev) => {
        if (prev && res.items.some((i) => i.id === prev)) return prev;
        return res.items[0]?.id || null;
      });
    } catch {
      // handled silently on initial mount
    }
  }, []);

  const loadProviders = useCallback(async () => {
    try {
      const list = await apiRequest<ProviderInfo[]>('/processing/providers');
      setProviders(list);
    } catch {
      // noop
    }
  }, []);

  useEffect(() => {
    loadImages();
    loadProviders();
  }, [loadImages, loadProviders]);

  const loadImageJobs = useCallback(async (imageId: string, preferredJobId?: string | null) => {
    try {
      const jobs = await apiRequest<ProcessingJob[]>(`/processing/jobs?image_id=${imageId}&limit=25`);
      setImageJobs(jobs);
      setActiveJob((prev) => {
        if (preferredJobId) {
          const match = jobs.find((j) => j.id === preferredJobId);
          if (match) return match;
        }
        if (prev && prev.image_id === imageId) {
          const updatedPrev = jobs.find((j) => j.id === prev.id);
          if (updatedPrev) return updatedPrev;
        }
        return jobs[0] || null;
      });
    } catch {
      setImageJobs([]);
      setActiveJob(null);
    }
  }, []);

  useEffect(() => {
    setVerifyResult(null);
    if (!selectedImageId) {
      setImageJobs([]);
      setActiveJob(null);
      return;
    }
    const requestedJobId = searchParams.get('jobId');
    loadImageJobs(selectedImageId, requestedJobId);
  }, [selectedImageId, searchParams, loadImageJobs]);

  useEffect(() => {
    if (!activeJob || (activeJob.status !== 'queued' && activeJob.status !== 'processing')) {
      return;
    }
    const timer = window.setInterval(async () => {
      try {
        const updated = await apiRequest<ProcessingJob>(`/processing/jobs/${activeJob.id}`);
        setActiveJob(updated);
        setImageJobs((prev) => {
          const exists = prev.some((j) => j.id === updated.id);
          return exists ? prev.map((j) => (j.id === updated.id ? updated : j)) : [updated, ...prev];
        });
        if (updated.status === 'completed' || updated.status === 'failed' || updated.status === 'cancelled') {
          loadImages();
          loadImageJobs(updated.image_id, updated.id);
          if (updated.status === 'completed') {
            notify('Processing completed', `${updated.model_name} finished processing.`, 'success');
          } else if (updated.status === 'failed') {
            notify('Processing failed', updated.error_message || 'Job failed.', 'error');
          }
        }
      } catch {
        // ignore transient poll errors
      }
    }, 1000);
    return () => window.clearInterval(timer);
  }, [activeJob, loadImages, loadImageJobs, notify]);

  const handleUploaded = (created: ImageAsset[]) => {
    notify('Evidence uploaded', `${created.length} CCTV image(s) validated and hashed.`, 'success');
    loadImages();
    if (created[0]) {
      setSelectedImageId(created[0].id);
      setImageJobs([]);
      setActiveJob(null);
    }
  };

  const handleSelectProvider = async (provider: ProviderInfo) => {
    if (provider.active) return;
    setSwitchingProvider(true);
    try {
      await apiRequest<ActiveProviderResponse>('/processing/active-provider', {
        method: 'PUT',
        body: JSON.stringify({
          provider_name: provider.provider_name,
          model_name: provider.model_name,
        }),
      });
      await loadProviders();
      notify('Active engine updated', `Selected ${provider.group_label} — ${provider.display_name}.`, 'info');
    } catch (err) {
      notify('Selection error', err instanceof ApiError ? err.message : 'Unable to switch active engine', 'error');
    } finally {
      setSwitchingProvider(false);
    }
  };

  const handleRemoveImage = async (imageId: string) => {
    try {
      await apiRequest(`/images/${imageId}`, { method: 'DELETE' });
      notify('Image removed', 'Unprocessed upload removed from queue.', 'info');
      setImages((prev) => prev.filter((i) => i.id !== imageId));
      if (selectedImageId === imageId) {
        setSelectedImageId(null);
        setActiveJob(null);
      }
    } catch (err) {
      notify('Unable to remove', err instanceof ApiError ? err.message : 'Error removing image', 'error');
    }
  };

  const handleProcess = async () => {
    if (!selectedImage || !activeProvider) return;
    setSubmittingJob(true);
    try {
      const job = await apiRequest<ProcessingJob>('/processing/jobs', {
        method: 'POST',
        body: JSON.stringify({
          image_id: selectedImage.id,
          provider_id: activeProvider.id,
          provider_name: activeProvider.provider_name,
          model_name: activeProvider.model_name,
          parameters: params,
        }),
      });
      setActiveJob(job);
      setImageJobs((prev) => [job, ...prev.filter((j) => j.id !== job.id)]);
      loadImages();
      if (job.status === 'completed') {
        notify('Processing completed', `${job.model_name} output ready for comparison.`, 'success');
      } else if (job.status === 'failed') {
        notify('Processing failed', job.error_message || 'Provider returned an error.', 'error');
      }
    } catch (err) {
      notify('Processing error', err instanceof ApiError ? err.message : 'Unable to start job', 'error');
    } finally {
      setSubmittingJob(false);
    }
  };

  const handleCancelJob = async (jobId: string) => {
    try {
      const updated = await apiRequest<ProcessingJob>(`/processing/jobs/${jobId}/cancel`, { method: 'POST' });
      setActiveJob(updated);
      setImageJobs((prev) => prev.map((j) => (j.id === updated.id ? updated : j)));
      loadImages();
      notify('Processing cancelled', 'Job cancelled.', 'warning');
    } catch (err) {
      notify('Cancel failed', err instanceof ApiError ? err.message : 'Unable to cancel job', 'error');
    }
  };

  const handleRetryJob = async (jobId: string) => {
    try {
      const retried = await apiRequest<ProcessingJob>(`/processing/jobs/${jobId}/retry`, { method: 'POST' });
      setActiveJob(retried);
      setImageJobs((prev) => [retried, ...prev.filter((j) => j.id !== retried.id)]);
      loadImages();
    } catch (err) {
      notify('Retry failed', err instanceof ApiError ? err.message : 'Unable to retry job', 'error');
    }
  };

  const handleVerifyIntegrity = async () => {
    if (!selectedImage) return;
    try {
      const res = await apiRequest<ImageVerifyResult>(`/images/${selectedImage.id}/verify`);
      setVerifyResult(res);
      notify(
        res.intact ? 'Integrity verified' : 'Integrity mismatch!',
        res.intact ? 'SHA-256 matches original intake hash.' : 'File hash differs from intake record!',
        res.intact ? 'success' : 'error'
      );
    } catch (err) {
      notify('Verification failed', err instanceof ApiError ? err.message : 'Unable to verify hash', 'error');
    }
  };

  const openAttachModal = async () => {
    setAttachModalOpen(true);
    try {
      const res = await apiRequest<{ items: Investigation[] }>('/investigations?limit=100');
      setInvestigations(res.items);
      if (res.items[0]) setAttachCaseId(res.items[0].id);
    } catch {
      // noop
    }
  };

  const handleAttachSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedImage || !attachCaseId) return;
    setAttaching(true);
    try {
      await apiRequest(`/investigations/${attachCaseId}/attachments`, {
        method: 'POST',
        body: JSON.stringify({ image_id: selectedImage.id, notes: attachNotes || null }),
      });
      notify('Evidence attached', 'Image linked to the selected investigation.', 'success');
      setAttachModalOpen(false);
      setAttachNotes('');
      loadImages();
    } catch (err) {
      notify('Attachment failed', err instanceof ApiError ? err.message : 'Unable to attach image', 'error');
    } finally {
      setAttaching(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-[#F5F0EC]">Image Enhancement Studio</h1>
        <p className="text-sm text-[#A79E9C] mt-1">
          Select a single processing engine, run enhancement on uploaded CCTV frames, and benchmark outputs side-by-side while preserving original evidence.
        </p>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        {/* Left Column: Upload & Evidence Queue */}
        <div className="xl:col-span-3 space-y-4">
          <Card className="p-4 space-y-4">
            <h2 className="text-sm font-semibold text-[#F5F0EC]">1. Upload CCTV Evidence</h2>
            <UploadDropzone onUploaded={handleUploaded} />
          </Card>

          <Card className="p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-[#F5F0EC]">Evidence Queue</h2>
              <span className="text-xs font-mono text-[#A79E9C]">{images.length}</span>
            </div>
            {images.length === 0 ? (
              <p className="text-xs text-[#A79E9C] py-4 text-center">
                No evidence images uploaded yet.
              </p>
            ) : (
              <div className="space-y-2 max-h-[420px] overflow-y-auto pr-1">
                {images.map((img) => (
                  <ImageQueueCard
                    key={img.id}
                    image={img}
                    selected={img.id === selectedImageId}
                    onSelect={() => setSelectedImageId(img.id)}
                    onRemove={() => handleRemoveImage(img.id)}
                  />
                ))}
              </div>
            )}
          </Card>
        </div>

        {/* Center Column: Comparison Viewer & Metadata */}
        <div className="xl:col-span-5 space-y-4">
          {!selectedImage ? (
            <Card className="p-8">
              <EmptyState
                icon={<ImagePlus className="h-6 w-6" />}
                title="Select or Upload a CCTV Frame"
                description="Upload a JPEG, PNG, or WebP screenshot on the left to inspect its metadata, verify its cryptographic hash, and benchmark an enhancement engine."
              />
            </Card>
          ) : (
            <>
              <ComparisonViewer
                image={selectedImage}
                job={activeJob}
                onAttachToInvestigation={openAttachModal}
              />

              <ProcessingStatusPanel
                job={activeJob}
                onCancel={handleCancelJob}
                onRetry={handleRetryJob}
              />

              {imageJobs.length > 0 && (
                <Card className="p-4 space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Layers className="h-4 w-4 text-[#B58863]" />
                      <h3 className="text-sm font-semibold text-[#F5F0EC]">Benchmark Runs for This Image</h3>
                    </div>
                    <span className="text-[11px] font-mono text-[#A79E9C]">{imageJobs.length} run(s)</span>
                  </div>
                  <p className="text-[11px] text-[#A79E9C]">
                    Select a completed run to compare against the preserved original image above, or switch engines on the right to benchmark another model on this same frame.
                  </p>
                  <div className="space-y-2 max-h-[260px] overflow-y-auto pr-1">
                    {imageJobs.map((run) => {
                      const isSelectedRun = activeJob?.id === run.id;
                      const totalDuration = run.processing_duration_ms ?? run.duration_ms;
                      return (
                        <button
                          key={run.id}
                          type="button"
                          onClick={() => setActiveJob(run)}
                          className={`w-full text-left rounded-lg border p-2.5 transition-colors cursor-pointer ${
                            isSelectedRun
                              ? 'bg-[#B58863]/16 border-[#B58863]'
                              : 'bg-[#161616] border-[#D3C3B9]/12 hover:border-[#D3C3B9]/30'
                          }`}
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex items-center gap-1.5 min-w-0">
                              <Badge tone={run.processing_method === 'ai_enhanced' ? 'bronze' : 'info'}>
                                {run.processing_method === 'ai_enhanced' ? 'AI-Enhanced' : 'Restored'}
                              </Badge>
                              <span className="text-xs font-semibold text-[#F5F0EC] truncate">
                                {run.provider_name || 'local'} / {run.model_name}
                              </span>
                            </div>
                            <div className="flex items-center gap-1.5 shrink-0">
                              {run.http_status != null && (
                                <span className="text-[10px] font-mono text-[#A79E9C]">
                                  HTTP {run.http_status}
                                </span>
                              )}
                              <Badge tone={statusTone(run.status)}>{formatLabel(run.status)}</Badge>
                            </div>
                          </div>
                          <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono text-[#A79E9C]">
                            <span>
                              {run.output_width && run.output_height
                                ? `${run.output_width}×${run.output_height} px • ${formatBytes(run.output_file_size_bytes)}`
                                : run.error_category
                                ? `${run.error_category}`
                                : formatLabel(run.status)}
                            </span>
                            <span>
                              {totalDuration != null ? formatDurationMs(totalDuration) : '—'}
                              {run.provider_duration_ms != null
                                ? ` (Inf ${formatDurationMs(run.provider_duration_ms)})`
                                : ''}
                              {' • '}
                              {run.cost_estimate === 0
                                ? '$0.0000'
                                : run.cost_estimate != null
                                ? `$${run.cost_estimate.toFixed(4)}`
                                : 'N/A'}
                            </span>
                          </div>
                        </button>
                      );
                    })}
                  </div>
                </Card>
              )}

              <Card className="p-4">
                <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-[#D3C3B9]/10">
                  <div>
                    <h3 className="text-sm font-semibold text-[#F5F0EC]">{selectedImage.original_filename}</h3>
                    <p className="text-xs text-[#A79E9C]">
                      Uploaded {formatDateTime(selectedImage.created_at)}
                      {selectedImage.camera_label ? ` • Camera: ${selectedImage.camera_label}` : ''}
                    </p>
                  </div>
                  <Button
                    size="sm"
                    variant="secondary"
                    icon={<ShieldCheck className="h-3.5 w-3.5" />}
                    onClick={handleVerifyIntegrity}
                  >
                    Verify SHA-256
                  </Button>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-3 text-xs">
                  <div>
                    <span className="text-[#A79E9C] block">Dimensions</span>
                    <span className="font-mono text-[#F5F0EC]">{selectedImage.width}×{selectedImage.height} px</span>
                  </div>
                  <div>
                    <span className="text-[#A79E9C] block">File Size</span>
                    <span className="font-mono text-[#F5F0EC]">{formatBytes(selectedImage.file_size_bytes)}</span>
                  </div>
                  <div>
                    <span className="text-[#A79E9C] block">Format</span>
                    <span className="font-mono text-[#F5F0EC]">{selectedImage.image_format}</span>
                  </div>
                  <div>
                    <span className="text-[#A79E9C] block">Uploader</span>
                    <span className="text-[#F5F0EC] truncate block">{selectedImage.uploaded_by_name || 'Officer'}</span>
                  </div>
                </div>

                {verifyResult && (
                  <div
                    className={`mt-3 rounded-lg p-2.5 text-xs flex items-center gap-2 border ${
                      verifyResult.intact
                        ? 'bg-emerald-950/40 border-emerald-500/30 text-emerald-200'
                        : 'bg-rose-950/40 border-rose-500/30 text-rose-200'
                    }`}
                  >
                    <CheckCircle2 className="h-4 w-4 shrink-0" />
                    <span className="font-mono truncate">
                      {verifyResult.intact ? 'INTACT' : 'TAMPERED'}: {verifyResult.actual_sha256}
                    </span>
                  </div>
                )}
              </Card>
            </>
          )}
        </div>

        {/* Right Column: AI Model Selector & Enhancement Settings */}
        <div className="xl:col-span-4">
          <Card className="p-4 space-y-4">
            <h2 className="text-sm font-semibold text-[#F5F0EC]">2. Model &amp; Enhancement Settings</h2>
            <EnhancementControls
              params={params}
              onChange={setParams}
              providers={providers}
              activeProvider={activeProvider}
              switchingProvider={switchingProvider}
              onSelectProvider={handleSelectProvider}
              onRefreshProviders={loadProviders}
              onProcess={handleProcess}
              disabled={!selectedImage || activeJob?.status === 'processing' || activeJob?.status === 'queued'}
              processing={submittingJob}
            />
          </Card>
        </div>
      </div>

      <Modal
        open={attachModalOpen}
        onClose={() => setAttachModalOpen(false)}
        title="Attach Evidence to Investigation"
        subtitle="Link this CCTV frame and its processing lineage to an active case record."
      >
        {investigations.length === 0 ? (
          <p className="text-sm text-[#A79E9C]">
            No accessible investigation records exist yet. Create an investigation first from the Investigations page.
          </p>
        ) : (
          <form onSubmit={handleAttachSubmit} className="space-y-4">
            <Select
              label="Target Investigation"
              value={attachCaseId}
              onChange={(e) => setAttachCaseId(e.target.value)}
              required
            >
              {investigations.map((inv) => (
                <option key={inv.id} value={inv.id}>
                  {inv.case_number} — {inv.title}
                </option>
              ))}
            </Select>
            <Textarea
              label="Attachment Notes (Optional)"
              rows={3}
              value={attachNotes}
              onChange={(e) => setAttachNotes(e.target.value)}
              placeholder="e.g., Frame captured at North Library Entrance 22:14"
            />
            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="ghost" onClick={() => setAttachModalOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" loading={attaching}>
                Attach Evidence
              </Button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
};
