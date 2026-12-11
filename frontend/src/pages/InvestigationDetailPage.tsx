import React, { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  ArrowLeft,
  Download,
  Edit3,
  FolderPlus,
  MessageSquarePlus,
  ShieldCheck,
  SlidersHorizontal,
  Trash2,
} from 'lucide-react';
import { apiRequest, ApiError, downloadProtectedFile } from '../api/client';
import { useAuth } from '../contexts/AuthContext';
import { useToast } from '../contexts/ToastContext';
import { useProtectedImageUrl } from '../hooks/useProtectedImageUrl';
import type {
  AssignableOfficer,
  ImageAsset,
  InvestigationAttachment,
  InvestigationCategory,
  InvestigationDetail,
  InvestigationPriority,
  InvestigationStatus,
} from '../types';
import { Badge, statusTone } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { Input, Select, Textarea } from '../components/ui/FormFields';
import { ConfirmDialog, EmptyState, Modal } from '../components/ui/Modal';
import { UploadDropzone } from '../components/studio/UploadDropzone';
import { formatDateTime, formatDurationMs, formatLabel, shortHash } from '../utils/format';

const AttachmentCard: React.FC<{
  attachment: InvestigationAttachment;
  canRemove: boolean;
  onRemoveClick: () => void;
}> = ({ attachment, canRemove, onRemoveClick }) => {
  const { notify } = useToast();
  const { url } = useProtectedImageUrl(`/images/${attachment.image_id}/thumbnail`);
  const img = attachment.image;
  const latest = img.latest_completed_job;

  return (
    <Card className="p-4 space-y-3">
      <div className="flex flex-col sm:flex-row gap-4">
        <div className="h-28 w-full sm:w-36 rounded-lg bg-[#161616] border border-[#D3C3B9]/12 overflow-hidden shrink-0 flex items-center justify-center">
          {url ? (
            <img src={url} alt={img.original_filename} className="h-full w-full object-cover" />
          ) : (
            <span className="text-xs font-mono text-[#A79E9C]">{img.image_format}</span>
          )}
        </div>
        <div className="flex-1 min-w-0 space-y-1.5">
          <div className="flex items-start justify-between gap-2">
            <div>
              <p className="text-sm font-semibold text-[#F5F0EC] truncate">{img.original_filename}</p>
              <p className="text-xs font-mono text-[#A79E9C]">
                {img.width}×{img.height} • {img.image_format} • SHA-256 {shortHash(img.sha256_hash)}
              </p>
            </div>
            <Badge tone={latest ? 'bronze' : 'slate'}>
              {latest
                ? latest.processing_method === 'ai_enhanced'
                  ? 'AI-Enhanced'
                  : 'Image-Processed'
                : 'Original Only'}
            </Badge>
          </div>
          {attachment.notes && <p className="text-xs text-[#D3C3B9]">{attachment.notes}</p>}
          <p className="text-[11px] text-[#A79E9C]">
            Attached by {attachment.attached_by_name} on {formatDateTime(attachment.attached_at)}
          </p>

          <div className="flex flex-wrap items-center gap-2 pt-2">
            <Link
              to={`/studio?imageId=${img.id}${latest ? `&jobId=${latest.job_id}` : ''}`}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#B58863] text-[#161616] px-3 py-1.5 text-xs font-semibold hover:bg-[#c59975]"
            >
              <SlidersHorizontal className="h-3.5 w-3.5" />
              Inspect / Compare
            </Link>
            <Button
              size="sm"
              variant="secondary"
              icon={<Download className="h-3.5 w-3.5" />}
              onClick={() =>
                downloadProtectedFile(`/images/${img.id}/original?download=true`, img.original_filename).catch((e) =>
                  notify('Download failed', e.message, 'error')
                )
              }
            >
              Original
            </Button>
            {latest && (
              <Button
                size="sm"
                variant="secondary"
                icon={<Download className="h-3.5 w-3.5" />}
                onClick={() =>
                  downloadProtectedFile(
                    `/processing/jobs/${latest.job_id}/output?download=true`,
                    `processed_${img.original_filename}.png`
                  ).catch((e) => notify('Download failed', e.message, 'error'))
                }
              >
                Processed
              </Button>
            )}
            {canRemove && (
              <Button size="sm" variant="danger" icon={<Trash2 className="h-3.5 w-3.5" />} onClick={onRemoveClick}>
                Detach
              </Button>
            )}
          </div>
        </div>
      </div>

      {/* Per-image processing history */}
      {attachment.processing_history.length > 0 && (
        <div className="pt-3 border-t border-[#D3C3B9]/10">
          <p className="text-[11px] uppercase tracking-wider text-[#A79E9C] mb-2">
            Processing History ({attachment.processing_history.length})
          </p>
          <div className="space-y-1.5">
            {attachment.processing_history.map((h) => (
              <div
                key={h.id}
                className="flex flex-wrap items-center justify-between gap-2 text-xs rounded-lg bg-[#161616]/70 px-3 py-1.5"
              >
                <span className="text-[#D3C3B9]">
                  {h.processing_method === 'ai_enhanced' ? 'AI-Enhanced' : 'Image-Processed'} ({h.model_name} v
                  {h.model_version})
                </span>
                <span className="text-[#A79E9C]">
                  {formatLabel(h.status)} • {formatDurationMs(h.duration_ms)} • {formatDateTime(h.recorded_at)}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </Card>
  );
};

export const InvestigationDetailPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const { user, isAdmin } = useAuth();
  const { notify } = useToast();

  const [detail, setDetail] = useState<InvestigationDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [noteContent, setNoteContent] = useState('');
  const [savingNote, setSavingNote] = useState(false);

  const [editOpen, setEditOpen] = useState(false);
  const [officers, setOfficers] = useState<AssignableOfficer[]>([]);
  const [editForm, setEditForm] = useState({
    title: '',
    description: '',
    incident_location: '',
    category: 'other' as InvestigationCategory,
    priority: 'medium' as InvestigationPriority,
    status: 'open' as InvestigationStatus,
    assigned_officer_id: '',
  });
  const [savingEdit, setSavingEdit] = useState(false);

  const [attachOpen, setAttachOpen] = useState(false);
  const [libraryImages, setLibraryImages] = useState<ImageAsset[]>([]);
  const [selectedImageId, setSelectedImageId] = useState('');
  const [attachNote, setAttachNote] = useState('');
  const [attaching, setAttaching] = useState(false);

  const [detachTargetId, setDetachTargetId] = useState<string | null>(null);
  const [detaching, setDetaching] = useState(false);

  const loadDetail = useCallback(async () => {
    if (!id) return;
    setLoading(true);
    try {
      const data = await apiRequest<InvestigationDetail>(`/investigations/${id}`);
      setDetail(data);
      setEditForm({
        title: data.title,
        description: data.description,
        incident_location: data.incident_location,
        category: data.category as InvestigationCategory,
        priority: data.priority as InvestigationPriority,
        status: data.status as InvestigationStatus,
        assigned_officer_id: data.assigned_officer_id || '',
      });
    } catch (err) {
      notify('Load error', err instanceof Error ? err.message : 'Unable to load investigation', 'error');
    } finally {
      setLoading(false);
    }
  }, [id, notify]);

  useEffect(() => {
    loadDetail();
    apiRequest<AssignableOfficer[]>('/investigations/assignable-officers')
      .then(setOfficers)
      .catch(() => {});
  }, [loadDetail]);

  const handleAddNote = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!id || !noteContent.trim()) return;
    setSavingNote(true);
    try {
      const updated = await apiRequest<InvestigationDetail>(`/investigations/${id}/notes`, {
        method: 'POST',
        body: JSON.stringify({ content: noteContent }),
      });
      setDetail(updated);
      setNoteContent('');
      notify('Note recorded', 'Internal investigation note added.', 'success');
    } catch (err) {
      notify('Error', err instanceof ApiError ? err.message : 'Failed to add note', 'error');
    } finally {
      setSavingNote(false);
    }
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!id) return;
    setSavingEdit(true);
    try {
      const updated = await apiRequest<InvestigationDetail>(`/investigations/${id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          ...editForm,
          assigned_officer_id: editForm.assigned_officer_id || null,
        }),
      });
      setDetail(updated);
      setEditOpen(false);
      notify('Case updated', 'Investigation record updated.', 'success');
    } catch (err) {
      notify('Update failed', err instanceof ApiError ? err.message : 'Failed to update case', 'error');
    } finally {
      setSavingEdit(false);
    }
  };

  const openAttachModal = async () => {
    setAttachOpen(true);
    try {
      const res = await apiRequest<{ items: ImageAsset[] }>('/images?archived=false&limit=100');
      setLibraryImages(res.items);
      if (res.items[0]) setSelectedImageId(res.items[0].id);
    } catch {
      // noop
    }
  };

  const handleAttachExisting = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!id || !selectedImageId) return;
    setAttaching(true);
    try {
      const updated = await apiRequest<InvestigationDetail>(`/investigations/${id}/attachments`, {
        method: 'POST',
        body: JSON.stringify({ image_id: selectedImageId, notes: attachNote || null }),
      });
      setDetail(updated);
      setAttachOpen(false);
      setAttachNote('');
      notify('Evidence attached', 'Image linked to investigation.', 'success');
    } catch (err) {
      notify('Attach failed', err instanceof ApiError ? err.message : 'Failed to attach image', 'error');
    } finally {
      setAttaching(false);
    }
  };

  const handleConfirmDetach = async () => {
    if (!id || !detachTargetId) return;
    setDetaching(true);
    try {
      const updated = await apiRequest<InvestigationDetail>(`/investigations/${id}/attachments/${detachTargetId}`, {
        method: 'DELETE',
      });
      setDetail(updated);
      setDetachTargetId(null);
      notify('Evidence detached', 'Attachment removed from case record.', 'info');
    } catch (err) {
      notify('Detach failed', err instanceof ApiError ? err.message : 'Permission denied or error', 'error');
    } finally {
      setDetaching(false);
    }
  };

  if (loading) {
    return <div className="text-sm text-[#A79E9C] p-6">Loading investigation details…</div>;
  }
  if (!detail) {
    return <Card className="p-6 text-sm text-rose-300">Investigation record unavailable.</Card>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1">
          <Link to="/investigations" className="inline-flex items-center gap-1.5 text-xs text-[#B58863] hover:underline">
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Investigations
          </Link>
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="font-mono text-sm text-[#B58863] font-semibold">{detail.case_number}</span>
            <h1 className="text-2xl font-bold text-[#F5F0EC]">{detail.title}</h1>
            <Badge tone={statusTone(detail.status)}>{formatLabel(detail.status)}</Badge>
            <Badge tone={statusTone(detail.priority)}>{formatLabel(detail.priority)}</Badge>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="secondary" icon={<Edit3 className="h-4 w-4" />} onClick={() => setEditOpen(true)}>
            Edit Case
          </Button>
          <Button icon={<FolderPlus className="h-4 w-4" />} onClick={openAttachModal}>
            Attach Evidence
          </Button>
        </div>
      </div>

      {/* Metadata Card */}
      <Card className="p-5 space-y-4">
        <p className="text-sm text-[#D3C3B9] leading-relaxed">{detail.description}</p>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 pt-3 border-t border-[#D3C3B9]/10 text-xs">
          <div>
            <span className="text-[#A79E9C] block">Category</span>
            <span className="text-[#F5F0EC] font-medium">{formatLabel(detail.category)}</span>
          </div>
          <div>
            <span className="text-[#A79E9C] block">Incident Location</span>
            <span className="text-[#F5F0EC] font-medium">{detail.incident_location}</span>
          </div>
          <div>
            <span className="text-[#A79E9C] block">Incident Date</span>
            <span className="text-[#F5F0EC] font-medium">{formatDateTime(detail.incident_date)}</span>
          </div>
          <div>
            <span className="text-[#A79E9C] block">Assigned Officer</span>
            <span className="text-[#F5F0EC] font-medium">{detail.assigned_officer_name || 'Unassigned'}</span>
          </div>
        </div>
      </Card>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Attached Evidence */}
        <div className="lg:col-span-2 space-y-4">
          <h2 className="text-base font-semibold text-[#F5F0EC]">
            Attached Evidence ({detail.attachments.length})
          </h2>
          {detail.attachments.length === 0 ? (
            <EmptyState
              icon={<ShieldCheck className="h-5 w-5" />}
              title="No Evidence Attached"
              description="Attach existing CCTV uploads or upload directly to this case."
              action={
                <Button size="sm" onClick={openAttachModal}>
                  Attach Evidence
                </Button>
              }
            />
          ) : (
            <div className="space-y-4">
              {detail.attachments.map((att) => {
                const canRemove =
                  isAdmin ||
                  (detail.created_by_id === user?.id && att.image.uploaded_by_id === user?.id);
                return (
                  <AttachmentCard
                    key={att.id}
                    attachment={att}
                    canRemove={canRemove}
                    onRemoveClick={() => setDetachTargetId(att.image_id)}
                  />
                );
              })}
            </div>
          )}
        </div>

        {/* Internal Notes */}
        <div className="space-y-4">
          <h2 className="text-base font-semibold text-[#F5F0EC]">Internal Investigation Notes</h2>
          <Card className="p-4 space-y-4">
            <form onSubmit={handleAddNote} className="space-y-2.5">
              <Textarea
                rows={3}
                value={noteContent}
                onChange={(e) => setNoteContent(e.target.value)}
                placeholder="Record factual observations or chain-of-custody notes…"
                required
              />
              <Button size="sm" type="submit" loading={savingNote} icon={<MessageSquarePlus className="h-3.5 w-3.5" />}>
                Add Note
              </Button>
            </form>

            <div className="divide-y divide-[#D3C3B9]/10">
              {detail.notes.length === 0 ? (
                <p className="text-xs text-[#A79E9C] py-3">No internal notes recorded yet.</p>
              ) : (
                detail.notes.map((n) => (
                  <div key={n.id} className="py-3 space-y-1">
                    <div className="flex items-center justify-between text-[11px]">
                      <span className="font-semibold text-[#D3C3B9]">{n.author_name}</span>
                      <span className="text-[#A79E9C]">{formatDateTime(n.created_at)}</span>
                    </div>
                    <p className="text-xs text-[#F5F0EC] whitespace-pre-wrap">{n.content}</p>
                  </div>
                ))
              )}
            </div>
          </Card>
        </div>
      </div>

      {/* Edit Case Modal */}
      <Modal open={editOpen} onClose={() => setEditOpen(false)} title="Update Investigation" maxWidthClass="max-w-xl">
        <form onSubmit={handleSaveEdit} className="space-y-4">
          <Input
            label="Incident Title"
            value={editForm.title}
            onChange={(e) => setEditForm({ ...editForm, title: e.target.value })}
            required
          />
          <Input
            label="Incident Location"
            value={editForm.incident_location}
            onChange={(e) => setEditForm({ ...editForm, incident_location: e.target.value })}
            required
          />
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <Select
              label="Status"
              value={editForm.status}
              onChange={(e) => setEditForm({ ...editForm, status: e.target.value as InvestigationStatus })}
            >
              {(['open', 'under_review', 'pending', 'resolved', 'closed'] as const).map((s) => (
                <option key={s} value={s}>{formatLabel(s)}</option>
              ))}
            </Select>
            <Select
              label="Priority"
              value={editForm.priority}
              onChange={(e) => setEditForm({ ...editForm, priority: e.target.value as InvestigationPriority })}
            >
              {(['low', 'medium', 'high', 'critical'] as const).map((p) => (
                <option key={p} value={p}>{formatLabel(p)}</option>
              ))}
            </Select>
            <Select
              label="Assigned Officer"
              value={editForm.assigned_officer_id}
              onChange={(e) => setEditForm({ ...editForm, assigned_officer_id: e.target.value })}
            >
              <option value="">Unassigned</option>
              {officers.map((o) => (
                <option key={o.id} value={o.id}>{o.full_name}</option>
              ))}
            </Select>
          </div>
          <Textarea
            label="Description"
            rows={4}
            value={editForm.description}
            onChange={(e) => setEditForm({ ...editForm, description: e.target.value })}
            required
          />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={() => setEditOpen(false)}>Cancel</Button>
            <Button type="submit" loading={savingEdit}>Save Changes</Button>
          </div>
        </form>
      </Modal>

      {/* Attach Evidence Modal */}
      <Modal
        open={attachOpen}
        onClose={() => setAttachOpen(false)}
        title="Attach CCTV Evidence"
        subtitle="Upload new footage directly or link an image from your accessible library."
        maxWidthClass="max-w-xl"
      >
        <div className="space-y-6">
          <div>
            <h4 className="text-xs font-semibold uppercase tracking-wider text-[#D3C3B9] mb-2">
              Option A: Upload New Image Directly to Case
            </h4>
            <UploadDropzone
              investigationId={id}
              onUploaded={() => {
                notify('Evidence uploaded & attached', 'Image added to case.', 'success');
                setAttachOpen(false);
                loadDetail();
              }}
            />
          </div>

          {libraryImages.length > 0 && (
            <form onSubmit={handleAttachExisting} className="space-y-3 pt-4 border-t border-[#D3C3B9]/12">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-[#D3C3B9]">
                Option B: Link Existing Library Image
              </h4>
              <Select
                label="Select Image"
                value={selectedImageId}
                onChange={(e) => setSelectedImageId(e.target.value)}
              >
                {libraryImages.map((img) => (
                  <option key={img.id} value={img.id}>
                    {img.original_filename} ({img.width}×{img.height})
                  </option>
                ))}
              </Select>
              <Input
                label="Attachment Note (Optional)"
                value={attachNote}
                onChange={(e) => setAttachNote(e.target.value)}
              />
              <div className="flex justify-end gap-2">
                <Button type="button" variant="ghost" onClick={() => setAttachOpen(false)}>Cancel</Button>
                <Button type="submit" loading={attaching}>Link Selected Image</Button>
              </div>
            </form>
          )}
        </div>
      </Modal>

      <ConfirmDialog
        open={Boolean(detachTargetId)}
        onClose={() => setDetachTargetId(null)}
        onConfirm={handleConfirmDetach}
        title="Detach Evidence from Investigation?"
        description="This removes the association from this case record. The original evidence image and its processing history remain preserved in the Image Library."
        confirmLabel="Detach Image"
        danger
        loading={detaching}
      />
    </div>
  );
};
