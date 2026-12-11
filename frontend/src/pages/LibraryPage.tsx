import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Archive,
  ArchiveRestore,
  CheckCircle2,
  Download,
  Images,
  LayoutGrid,
  List,
  Search,
  ShieldCheck,
  SlidersHorizontal,
} from 'lucide-react';
import { apiRequest, ApiError, downloadProtectedFile } from '../api/client';
import { useToast } from '../contexts/ToastContext';
import { useProtectedImageUrl } from '../hooks/useProtectedImageUrl';
import type { ImageAsset, ImageVerifyResult, ProcessingHistoryEntry } from '../types';
import { Badge, statusTone } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { ConfirmDialog, EmptyState, Modal } from '../components/ui/Modal';
import { formatBytes, formatDateTime, formatDurationMs, formatLabel, shortHash } from '../utils/format';

const ProtectedThumb: React.FC<{ image: ImageAsset; className?: string }> = ({ image, className = '' }) => {
  const { url } = useProtectedImageUrl(`/images/${image.id}/thumbnail`);
  if (!url) {
    return (
      <div className={`bg-[#161616] flex items-center justify-center text-xs font-mono text-[#A79E9C] ${className}`}>
        {image.image_format}
      </div>
    );
  }
  return <img src={url} alt={image.original_filename} className={`object-cover ${className}`} />;
};

function methodBadge(img: ImageAsset) {
  const latest = img.latest_completed_job;
  if (!latest) return <Badge tone="slate">Original</Badge>;
  if (latest.processing_method === 'ai_enhanced') return <Badge tone="bronze">AI-Enhanced</Badge>;
  return <Badge tone="info">Image-Processed</Badge>;
}

export const LibraryPage: React.FC = () => {
  const { notify } = useToast();
  const [items, setItems] = useState<ImageAsset[]>([]);
  const [loading, setLoading] = useState(true);
  const [viewMode, setViewMode] = useState<'grid' | 'list'>('grid');

  const [search, setSearch] = useState('');
  const [archivedFilter, setArchivedFilter] = useState<'false' | 'true' | 'all'>('false');
  const [processingState, setProcessingState] = useState('');
  const [sortBy, setSortBy] = useState('created_at');

  const [detailImage, setDetailImage] = useState<ImageAsset | null>(null);
  const [detailHistory, setDetailHistory] = useState<ProcessingHistoryEntry[]>([]);
  const [verifyResult, setVerifyResult] = useState<ImageVerifyResult | null>(null);

  const [archiveTarget, setArchiveTarget] = useState<ImageAsset | null>(null);
  const [archiving, setArchiving] = useState(false);

  const loadImages = useCallback(async () => {
    setLoading(true);
    const qs = new URLSearchParams();
    if (search.trim()) qs.set('search', search.trim());
    if (archivedFilter !== 'all') qs.set('archived', archivedFilter);
    if (processingState) qs.set('processing_state', processingState);
    qs.set('sort_by', sortBy);
    qs.set('sort_dir', 'desc');

    try {
      const res = await apiRequest<{ items: ImageAsset[]; total: number }>(`/images?${qs.toString()}`);
      setItems(res.items);
    } catch (err) {
      notify('Load error', err instanceof Error ? err.message : 'Unable to load image library', 'error');
    } finally {
      setLoading(false);
    }
  }, [search, archivedFilter, processingState, sortBy, notify]);

  useEffect(() => {
    loadImages();
  }, [loadImages]);

  const openDetails = async (img: ImageAsset) => {
    setDetailImage(img);
    setVerifyResult(null);
    try {
      const hist = await apiRequest<ProcessingHistoryEntry[]>(`/processing/history?image_id=${img.id}`);
      setDetailHistory(hist);
    } catch {
      setDetailHistory([]);
    }
  };

  const handleVerify = async (imageId: string) => {
    try {
      const res = await apiRequest<ImageVerifyResult>(`/images/${imageId}/verify`);
      setVerifyResult(res);
      notify(
        res.intact ? 'SHA-256 verified' : 'Integrity check failed',
        res.intact ? 'Original evidence file is unmodified.' : 'Hash mismatch detected!',
        res.intact ? 'success' : 'error'
      );
    } catch (err) {
      notify('Verification failed', err instanceof ApiError ? err.message : 'Error', 'error');
    }
  };

  const handleArchiveToggle = async () => {
    if (!archiveTarget) return;
    setArchiving(true);
    try {
      const endpoint = archiveTarget.is_archived
        ? `/images/${archiveTarget.id}/unarchive`
        : `/images/${archiveTarget.id}/archive`;
      await apiRequest(endpoint, { method: 'POST' });
      notify(
        archiveTarget.is_archived ? 'Evidence restored' : 'Evidence archived',
        `${archiveTarget.original_filename} updated.`,
        'success'
      );
      setArchiveTarget(null);
      setDetailImage(null);
      loadImages();
    } catch (err) {
      notify('Action failed', err instanceof ApiError ? err.message : 'Unable to update archive state', 'error');
    } finally {
      setArchiving(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-[#F5F0EC]">Evidence Image Library</h1>
          <p className="text-sm text-[#A79E9C] mt-1">
            Centralized, access-controlled repository distinguishing immutable originals from processed derivatives.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button
            size="sm"
            variant={viewMode === 'grid' ? 'primary' : 'secondary'}
            icon={<LayoutGrid className="h-4 w-4" />}
            onClick={() => setViewMode('grid')}
          >
            Grid
          </Button>
          <Button
            size="sm"
            variant={viewMode === 'list' ? 'primary' : 'secondary'}
            icon={<List className="h-4 w-4" />}
            onClick={() => setViewMode('list')}
          >
            List
          </Button>
        </div>
      </div>

      {/* Filters */}
      <Card className="p-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          <div className="lg:col-span-2 relative">
            <Search className="h-4 w-4 text-[#A79E9C] absolute left-3 top-2.5" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search filename, camera label, SHA-256…"
              className="w-full rounded-lg bg-[#161616] border border-[#D3C3B9]/18 pl-9 pr-3 py-2 text-sm text-[#F5F0EC] placeholder-[#A79E9C]/60 focus:outline-none focus:border-[#B58863]"
            />
          </div>
          <select
            value={processingState}
            onChange={(e) => setProcessingState(e.target.value)}
            className="rounded-lg bg-[#161616] border border-[#D3C3B9]/18 px-3 py-2 text-sm text-[#F5F0EC]"
          >
            <option value="">All Enhancement Types</option>
            <option value="original_only">Original Only</option>
            <option value="conventional">Image-Processed (CV)</option>
            <option value="ai_enhanced">AI-Enhanced</option>
          </select>
          <select
            value={archivedFilter}
            onChange={(e) => setArchivedFilter(e.target.value as 'false' | 'true' | 'all')}
            className="rounded-lg bg-[#161616] border border-[#D3C3B9]/18 px-3 py-2 text-sm text-[#F5F0EC]"
          >
            <option value="false">Active Evidence</option>
            <option value="true">Archived Evidence</option>
            <option value="all">All (Active + Archived)</option>
          </select>
          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
            className="rounded-lg bg-[#161616] border border-[#D3C3B9]/18 px-3 py-2 text-sm text-[#F5F0EC]"
          >
            <option value="created_at">Sort: Upload Date</option>
            <option value="original_filename">Sort: Filename</option>
            <option value="file_size_bytes">Sort: File Size</option>
            <option value="status">Sort: Status</option>
          </select>
        </div>
      </Card>

      {loading ? (
        <div className="text-sm text-[#A79E9C] p-6">Loading image library…</div>
      ) : items.length === 0 ? (
        <Card className="p-6">
          <EmptyState
            icon={<Images className="h-5 w-5" />}
            title="No Matching Evidence Images"
            description="Upload CCTV screenshots in the Enhancement Studio or adjust your filters."
            action={
              <Link to="/studio">
                <Button size="sm">Open Enhancement Studio</Button>
              </Link>
            }
          />
        </Card>
      ) : viewMode === 'grid' ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
          {items.map((img) => (
            <Card key={img.id} className="overflow-hidden flex flex-col">
              <div
                onClick={() => openDetails(img)}
                className="h-44 bg-[#161616] relative cursor-pointer overflow-hidden border-b border-[#D3C3B9]/10"
              >
                <ProtectedThumb image={img} className="w-full h-full" />
                <div className="absolute top-2.5 left-2.5 flex gap-1.5">
                  {methodBadge(img)}
                  {img.is_archived && <Badge tone="warning">Archived</Badge>}
                </div>
              </div>
              <div className="p-4 flex-1 flex flex-col justify-between space-y-3">
                <div>
                  <button
                    type="button"
                    onClick={() => openDetails(img)}
                    className="text-sm font-semibold text-[#F5F0EC] hover:text-[#B58863] truncate block w-full text-left cursor-pointer"
                  >
                    {img.original_filename}
                  </button>
                  <p className="text-xs font-mono text-[#A79E9C] mt-0.5">
                    {img.width}×{img.height} • {formatBytes(img.file_size_bytes)}
                  </p>
                  <p className="text-[11px] text-[#A79E9C] mt-1">
                    {img.investigations.length > 0
                      ? `Case: ${img.investigations.map((c) => c.case_number).join(', ')}`
                      : 'Unassigned to investigation'}
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-1.5 pt-2 border-t border-[#D3C3B9]/10">
                  <Link
                    to={`/studio?imageId=${img.id}${img.latest_completed_job ? `&jobId=${img.latest_completed_job.job_id}` : ''}`}
                    className="inline-flex items-center gap-1 rounded-md bg-[#3D4D55]/60 px-2.5 py-1 text-xs text-[#F5F0EC] hover:bg-[#3D4D55]"
                  >
                    <SlidersHorizontal className="h-3 w-3" />
                    Studio
                  </Link>
                  <Button
                    size="sm"
                    variant="ghost"
                    icon={<Download className="h-3 w-3" />}
                    onClick={() =>
                      downloadProtectedFile(`/images/${img.id}/original?download=true`, img.original_filename).catch((e) =>
                        notify('Error', e.message, 'error')
                      )
                    }
                  >
                    Orig
                  </Button>
                  {img.latest_completed_job && (
                    <Button
                      size="sm"
                      variant="ghost"
                      icon={<Download className="h-3 w-3" />}
                      onClick={() =>
                        downloadProtectedFile(
                          `/processing/jobs/${img.latest_completed_job!.job_id}/output?download=true`,
                          `processed_${img.original_filename}.png`
                        ).catch((e) => notify('Error', e.message, 'error'))
                      }
                    >
                      Out
                    </Button>
                  )}
                </div>
              </div>
            </Card>
          ))}
        </div>
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-[#D3C3B9]/12 bg-[#161616]/60 text-[11px] uppercase tracking-wider text-[#A79E9C]">
                  <th className="py-3 px-4">Evidence</th>
                  <th className="py-3 px-4">Dimensions</th>
                  <th className="py-3 px-4">Type</th>
                  <th className="py-3 px-4">Investigation(s)</th>
                  <th className="py-3 px-4">SHA-256</th>
                  <th className="py-3 px-4">Uploaded</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#D3C3B9]/10 text-sm">
                {items.map((img) => (
                  <tr key={img.id} className="hover:bg-[#3D4D55]/20">
                    <td className="py-3 px-4">
                      <div className="flex items-center gap-3">
                        <ProtectedThumb image={img} className="h-10 w-14 rounded-md shrink-0" />
                        <button
                          type="button"
                          onClick={() => openDetails(img)}
                          className="font-medium text-[#F5F0EC] hover:text-[#B58863] text-left cursor-pointer"
                        >
                          {img.original_filename}
                        </button>
                      </div>
                    </td>
                    <td className="py-3 px-4 font-mono text-xs text-[#D3C3B9]">
                      {img.width}×{img.height}
                    </td>
                    <td className="py-3 px-4">{methodBadge(img)}</td>
                    <td className="py-3 px-4 text-xs text-[#D3C3B9]">
                      {img.investigations.length > 0
                        ? img.investigations.map((c) => c.case_number).join(', ')
                        : '—'}
                    </td>
                    <td className="py-3 px-4 font-mono text-xs text-[#A79E9C]">{shortHash(img.sha256_hash)}</td>
                    <td className="py-3 px-4 text-xs text-[#A79E9C]">{formatDateTime(img.created_at)}</td>
                    <td className="py-3 px-4 text-right space-x-2 whitespace-nowrap">
                      <Button size="sm" variant="ghost" onClick={() => openDetails(img)}>
                        Details
                      </Button>
                      <Button size="sm" variant="secondary" onClick={() => setArchiveTarget(img)}>
                        {img.is_archived ? 'Restore' : 'Archive'}
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* Detail Modal */}
      <Modal
        open={Boolean(detailImage)}
        onClose={() => setDetailImage(null)}
        title={detailImage?.original_filename || 'Evidence Details'}
        subtitle="Immutable intake record and derivative lineage"
        maxWidthClass="max-w-2xl"
      >
        {detailImage && (
          <div className="space-y-5">
            <div className="flex flex-col sm:flex-row gap-4">
              <ProtectedThumb image={detailImage} className="w-full sm:w-48 h-36 rounded-lg border border-[#D3C3B9]/15" />
              <div className="flex-1 space-y-2 text-xs">
                <div className="flex flex-wrap gap-2">
                  {methodBadge(detailImage)}
                  <Badge tone={statusTone(detailImage.status)}>{formatLabel(detailImage.status)}</Badge>
                  {detailImage.is_archived && <Badge tone="warning">Archived</Badge>}
                </div>
                <p className="text-[#D3C3B9]">
                  Dimensions: <strong className="font-mono text-[#F5F0EC]">{detailImage.width}×{detailImage.height}</strong> ({detailImage.image_format}, {formatBytes(detailImage.file_size_bytes)})
                </p>
                <p className="text-[#D3C3B9]">
                  Uploaded by: <strong className="text-[#F5F0EC]">{detailImage.uploaded_by_name}</strong> on {formatDateTime(detailImage.created_at)}
                </p>
                <p className="font-mono text-[11px] text-[#A79E9C] break-all">
                  SHA-256: {detailImage.sha256_hash}
                </p>
                <div className="flex flex-wrap gap-2 pt-1">
                  <Button size="sm" variant="secondary" icon={<ShieldCheck className="h-3.5 w-3.5" />} onClick={() => handleVerify(detailImage.id)}>
                    Verify Hash
                  </Button>
                  <Button
                    size="sm"
                    variant="secondary"
                    icon={<Download className="h-3.5 w-3.5" />}
                    onClick={() =>
                      downloadProtectedFile(`/images/${detailImage.id}/original?download=true`, detailImage.original_filename)
                    }
                  >
                    Download Original
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    icon={detailImage.is_archived ? <ArchiveRestore className="h-3.5 w-3.5" /> : <Archive className="h-3.5 w-3.5" />}
                    onClick={() => setArchiveTarget(detailImage)}
                  >
                    {detailImage.is_archived ? 'Restore' : 'Archive'}
                  </Button>
                </div>
              </div>
            </div>

            {verifyResult && (
              <div
                className={`rounded-lg p-3 text-xs flex items-center gap-2 border ${
                  verifyResult.intact
                    ? 'bg-emerald-950/40 border-emerald-500/30 text-emerald-200'
                    : 'bg-rose-950/40 border-rose-500/30 text-rose-200'
                }`}
              >
                <CheckCircle2 className="h-4 w-4 shrink-0" />
                <span>
                  {verifyResult.intact
                    ? 'Cryptographic verification passed: file bytes match intake SHA-256.'
                    : 'Integrity warning: computed SHA-256 does not match stored intake digest.'}
                </span>
              </div>
            )}

            <div>
              <h4 className="text-xs uppercase tracking-wider text-[#A79E9C] mb-2">
                Processing History ({detailHistory.length})
              </h4>
              {detailHistory.length === 0 ? (
                <p className="text-xs text-[#A79E9C]">No processing operations performed on this image yet.</p>
              ) : (
                <div className="space-y-2 max-h-48 overflow-y-auto">
                  {detailHistory.map((h) => (
                    <div key={h.id} className="rounded-lg bg-[#161616] border border-[#D3C3B9]/10 p-3 text-xs flex flex-wrap justify-between gap-2">
                      <div>
                        <span className="font-semibold text-[#F5F0EC]">
                          {h.processing_method === 'ai_enhanced' ? 'AI-Enhanced' : 'Image-Processed'}
                        </span>
                        <span className="text-[#A79E9C]"> • {h.model_name} v{h.model_version}</span>
                      </div>
                      <span className="text-[#A79E9C]">
                        {formatLabel(h.status)} • {formatDurationMs(h.duration_ms)} • {formatDateTime(h.recorded_at)}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </Modal>

      <ConfirmDialog
        open={Boolean(archiveTarget)}
        onClose={() => setArchiveTarget(null)}
        onConfirm={handleArchiveToggle}
        title={archiveTarget?.is_archived ? 'Restore Archived Evidence?' : 'Archive Evidence Image?'}
        description={
          archiveTarget?.is_archived
            ? 'Restores this evidence image to active views while preserving all SHA-256 digests and history.'
            : 'Moves this image out of active studio queues without deleting original evidence or audit records.'
        }
        confirmLabel={archiveTarget?.is_archived ? 'Restore Image' : 'Archive Image'}
        loading={archiving}
      />
    </div>
  );
};
