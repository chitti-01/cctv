import React, { useRef, useState } from 'react';
import { AlertCircle, UploadCloud, X } from 'lucide-react';
import { uploadWithProgress, type UploadHandle } from '../../api/client';
import type { ImageAsset } from '../../types';
import { Button } from '../ui/Button';

interface ActiveUpload {
  id: string;
  filename: string;
  size: number;
  progress: number;
  error?: string;
  handle?: UploadHandle<ImageAsset[]>;
}

interface UploadDropzoneProps {
  investigationId?: string;
  onUploaded: (images: ImageAsset[]) => void;
}

const ALLOWED_TYPES = new Set(['image/jpeg', 'image/jpg', 'image/png', 'image/webp']);
const MAX_CLIENT_BYTES = 25 * 1024 * 1024;

export const UploadDropzone: React.FC<UploadDropzoneProps> = ({ investigationId, onUploaded }) => {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);
  const [cameraLabel, setCameraLabel] = useState('');
  const [uploads, setUploads] = useState<ActiveUpload[]>([]);

  const startUploadForFiles = (fileList: FileList | File[]) => {
    const files = Array.from(fileList);
    if (!files.length) return;

    files.forEach((file) => {
      const uploadId = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
      const extOk = /\.(jpe?g|png|webp)$/i.test(file.name);
      if (!ALLOWED_TYPES.has(file.type) && !extOk) {
        setUploads((prev) => [
          { id: uploadId, filename: file.name, size: file.size, progress: 0, error: 'Unsupported format. Use JPEG, PNG, or WebP.' },
          ...prev,
        ]);
        return;
      }
      if (file.size > MAX_CLIENT_BYTES) {
        setUploads((prev) => [
          { id: uploadId, filename: file.name, size: file.size, progress: 0, error: 'File exceeds 25 MB upload limit.' },
          ...prev,
        ]);
        return;
      }

      const formData = new FormData();
      formData.append('files', file);
      if (investigationId) formData.append('investigation_id', investigationId);
      if (cameraLabel.trim()) formData.append('camera_label', cameraLabel.trim());

      const handle = uploadWithProgress<ImageAsset[]>('/images/upload', formData, (pct) => {
        setUploads((prev) => prev.map((u) => (u.id === uploadId ? { ...u, progress: pct } : u)));
      });

      setUploads((prev) => [
        { id: uploadId, filename: file.name, size: file.size, progress: 5, handle },
        ...prev,
      ]);

      handle.promise
        .then((created) => {
          onUploaded(created);
          setUploads((prev) => prev.filter((u) => u.id !== uploadId));
        })
        .catch((err) => {
          const msg = err instanceof Error ? err.message : 'Upload failed.';
          setUploads((prev) => prev.map((u) => (u.id === uploadId ? { ...u, error: msg } : u)));
        });
    });
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragging(false);
    if (e.dataTransfer.files?.length) {
      startUploadForFiles(e.dataTransfer.files);
    }
  };

  return (
    <div className="space-y-3">
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
        className={`rounded-xl border-2 border-dashed p-5 text-center transition-colors ${
          dragging
            ? 'border-[#B58863] bg-[#B58863]/10'
            : 'border-[#D3C3B9]/20 bg-[#161616]/60 hover:border-[#B58863]/50'
        }`}
      >
        <input
          ref={inputRef}
          type="file"
          multiple
          accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
          className="hidden"
          onChange={(e) => {
            if (e.target.files) startUploadForFiles(e.target.files);
            e.target.value = '';
          }}
        />
        <UploadCloud className="h-7 w-7 text-[#B58863] mx-auto mb-2" />
        <p className="text-sm font-medium text-[#F5F0EC]">
          Drag and drop CCTV screenshots here
        </p>
        <p className="text-xs text-[#A79E9C] mt-1">
          JPEG, JPG, PNG, WebP • Max 25 MB per file • Originals hashed (SHA-256) &amp; preserved
        </p>
        <div className="mt-3 flex flex-col sm:flex-row items-center justify-center gap-2">
          <input
            type="text"
            value={cameraLabel}
            onChange={(e) => setCameraLabel(e.target.value)}
            placeholder="Optional camera label (e.g. CAM-N-GATE-04)"
            className="w-full sm:w-64 rounded-lg bg-[#1E2326] border border-[#D3C3B9]/18 px-3 py-1.5 text-xs text-[#F5F0EC] placeholder-[#A79E9C]/60 focus:outline-none focus:border-[#B58863]"
          />
          <Button size="sm" variant="secondary" type="button" onClick={() => inputRef.current?.click()}>
            Browse Files
          </Button>
        </div>
      </div>

      {uploads.length > 0 && (
        <div className="space-y-2">
          {uploads.map((u) => (
            <div
              key={u.id}
              className="rounded-lg bg-[#1E2326] border border-[#D3C3B9]/15 px-3 py-2 text-xs space-y-1.5"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="truncate font-medium text-[#F5F0EC]">{u.filename}</span>
                <div className="flex items-center gap-2 shrink-0">
                  {!u.error && <span className="font-mono text-[#D3C3B9]">{u.progress}%</span>}
                  <button
                    type="button"
                    onClick={() => {
                      u.handle?.cancel();
                      setUploads((prev) => prev.filter((item) => item.id !== u.id));
                    }}
                    className="text-[#A79E9C] hover:text-rose-300"
                    title="Cancel or dismiss"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
              {u.error ? (
                <div className="flex items-center gap-1.5 text-rose-300">
                  <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                  <span>{u.error}</span>
                </div>
              ) : (
                <div className="h-1.5 w-full rounded-full bg-[#161616] overflow-hidden">
                  <div className="h-full bg-[#B58863] transition-all" style={{ width: `${u.progress}%` }} />
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
