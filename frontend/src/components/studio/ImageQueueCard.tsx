import React from 'react';
import { Trash2 } from 'lucide-react';
import { useProtectedImageUrl } from '../../hooks/useProtectedImageUrl';
import type { ImageAsset } from '../../types';
import { formatBytes, formatDateTime, formatLabel } from '../../utils/format';
import { Badge, statusTone } from '../ui/Badge';

interface ImageQueueCardProps {
  image: ImageAsset;
  selected: boolean;
  onSelect: () => void;
  onRemove?: () => void;
}

export const ImageQueueCard: React.FC<ImageQueueCardProps> = ({
  image,
  selected,
  onSelect,
  onRemove,
}) => {
  const { url } = useProtectedImageUrl(`/images/${image.id}/thumbnail`);
  const canDeletePreProcessing = image.status === 'uploaded' && image.investigations.length === 0;

  return (
    <div
      onClick={onSelect}
      className={`group rounded-xl p-2.5 border transition-colors cursor-pointer flex gap-3 items-center ${
        selected
          ? 'bg-[#3D4D55]/45 border-[#B58863]'
          : 'bg-[#1E2326]/80 border-[#D3C3B9]/12 hover:border-[#D3C3B9]/30'
      }`}
    >
      <div className="h-14 w-16 rounded-lg bg-[#161616] overflow-hidden shrink-0 border border-[#D3C3B9]/10 flex items-center justify-center">
        {url ? (
          <img src={url} alt={image.original_filename} className="h-full w-full object-cover" />
        ) : (
          <span className="text-[10px] text-[#A79E9C] font-mono">{image.image_format}</span>
        )}
      </div>

      <div className="flex-1 min-w-0">
        <div className="flex items-center justify-between gap-2">
          <p className="text-xs font-semibold text-[#F5F0EC] truncate">{image.original_filename}</p>
          {canDeletePreProcessing && onRemove && (
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                onRemove();
              }}
              className="text-[#A79E9C] hover:text-rose-400 p-1 rounded"
              title="Remove image before processing"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
        <p className="text-[11px] font-mono text-[#A79E9C] mt-0.5">
          {image.width}×{image.height} • {image.image_format} • {formatBytes(image.file_size_bytes)}
        </p>
        <div className="mt-1.5 flex items-center justify-between gap-2">
          <Badge tone={statusTone(image.status)}>{formatLabel(image.status)}</Badge>
          <span className="text-[10px] text-[#A79E9C] truncate">{formatDateTime(image.created_at)}</span>
        </div>
      </div>
    </div>
  );
};
