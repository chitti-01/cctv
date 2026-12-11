import React, { useEffect, useRef, useState } from 'react';
import {
  Columns2,
  Download,
  Eye,
  FolderPlus,
  Maximize2,
  Minimize2,
  RotateCcw,
  ShieldCheck,
  SlidersHorizontal,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import { downloadProtectedFile } from '../../api/client';
import { useToast } from '../../contexts/ToastContext';
import { useProtectedImageUrl } from '../../hooks/useProtectedImageUrl';
import type { ImageAsset, ProcessingJob } from '../../types';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';

interface ComparisonViewerProps {
  image: ImageAsset;
  job: ProcessingJob | null;
  onAttachToInvestigation: () => void;
}

export const ComparisonViewer: React.FC<ComparisonViewerProps> = ({
  image,
  job,
  onAttachToInvestigation,
}) => {
  const { notify } = useToast();
  const containerRef = useRef<HTMLDivElement | null>(null);
  const viewportRef = useRef<HTMLDivElement | null>(null);

  const [mode, setMode] = useState<'slider' | 'side-by-side' | 'original'>('slider');
  const [sliderPos, setSliderPos] = useState(50);
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [draggingPan, setDraggingPan] = useState(false);
  const [draggingSlider, setDraggingSlider] = useState(false);
  const [fullscreen, setFullscreen] = useState(false);
  const panStartRef = useRef({ x: 0, y: 0, panX: 0, panY: 0 });

  const originalUrlState = useProtectedImageUrl(`/images/${image.id}/original`);
  const hasCompletedJob = Boolean(job && job.status === 'completed');
  const processedUrlState = useProtectedImageUrl(
    hasCompletedJob && job ? `/processing/jobs/${job.id}/output` : null
  );

  useEffect(() => {
    const onFsChange = () => {
      setFullscreen(Boolean(document.fullscreenElement));
    };
    document.addEventListener('fullscreenchange', onFsChange);
    return () => document.removeEventListener('fullscreenchange', onFsChange);
  }, []);

  const resetView = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  };

  const toggleFullscreen = async () => {
    if (!containerRef.current) return;
    try {
      if (!document.fullscreenElement) {
        await containerRef.current.requestFullscreen();
      } else {
        await document.exitFullscreen();
      }
    } catch {
      setFullscreen((v) => !v);
    }
  };

  const outputLabel =
    job?.processing_method === 'ai_enhanced'
      ? `AI-ENHANCED (${job.model_name || 'AI'})`
      : 'IMAGE RESTORED';

  const disclosureText =
    job?.disclosure ||
    (job?.processing_method === 'ai_enhanced'
      ? 'GENERATIVE AI RECONSTRUCTION — NOT VERIFIED EVIDENCE.'
      : 'IMAGE RESTORED — ORIGINAL PRESERVED.');

  const handlePointerDownViewport = (e: React.PointerEvent<HTMLDivElement>) => {
    if (draggingSlider) return;
    setDraggingPan(true);
    panStartRef.current = { x: e.clientX, y: e.clientY, panX: pan.x, panY: pan.y };
  };

  const handlePointerMoveViewport = (e: React.PointerEvent<HTMLDivElement>) => {
    if (draggingSlider && e.currentTarget) {
      const rect = e.currentTarget.getBoundingClientRect();
      const pct = Math.max(2, Math.min(98, ((e.clientX - rect.left) / rect.width) * 100));
      setSliderPos(pct);
      return;
    }
    if (draggingPan) {
      const dx = e.clientX - panStartRef.current.x;
      const dy = e.clientY - panStartRef.current.y;
      setPan({ x: panStartRef.current.panX + dx, y: panStartRef.current.panY + dy });
    }
  };

  const handlePointerUp = () => {
    setDraggingPan(false);
    setDraggingSlider(false);
  };

  useEffect(() => {
    const el = viewportRef.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const delta = e.deltaY < 0 ? 0.2 : -0.2;
      setZoom((z) => Math.max(0.5, Math.min(6, Number((z + delta).toFixed(2)))));
    };
    el.addEventListener('wheel', onWheel, { passive: false });
    return () => el.removeEventListener('wheel', onWheel);
  }, []);

  const handleDownloadOriginal = async () => {
    try {
      await downloadProtectedFile(`/images/${image.id}/original?download=true`, image.original_filename);
      notify('Original downloaded', 'Unmodified original evidence exported.', 'success');
    } catch (err) {
      notify('Download failed', err instanceof Error ? err.message : 'Unable to download', 'error');
    }
  };

  const handleDownloadProcessed = async () => {
    if (!job) return;
    try {
      await downloadProtectedFile(
        `/processing/jobs/${job.id}/output?download=true`,
        `processed_${image.original_filename}.png`
      );
      notify('Processed output downloaded', 'Derivative image exported and logged.', 'success');
    } catch (err) {
      notify('Download failed', err instanceof Error ? err.message : 'Unable to download', 'error');
    }
  };

  const transformStyle: React.CSSProperties = {
    transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
    transformOrigin: 'center center',
    transition: draggingPan ? 'none' : 'transform 120ms ease-out',
  };

  return (
    <div
      ref={containerRef}
      className={`institutional-surface rounded-xl overflow-hidden flex flex-col ${
        fullscreen ? 'fixed inset-0 z-50 rounded-none' : ''
      }`}
    >
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 border-b border-[#D3C3B9]/12 bg-[#1A1D1F]">
        <div className="flex flex-wrap items-center gap-1.5">
          {hasCompletedJob && (
            <>
              <Button
                size="sm"
                variant={mode === 'slider' ? 'primary' : 'ghost'}
                icon={<SlidersHorizontal className="h-3.5 w-3.5" />}
                onClick={() => setMode('slider')}
              >
                Slider
              </Button>
              <Button
                size="sm"
                variant={mode === 'side-by-side' ? 'primary' : 'ghost'}
                icon={<Columns2 className="h-3.5 w-3.5" />}
                onClick={() => setMode('side-by-side')}
              >
                Side-by-Side
              </Button>
            </>
          )}
          <Button
            size="sm"
            variant={mode === 'original' || !hasCompletedJob ? 'primary' : 'ghost'}
            icon={<Eye className="h-3.5 w-3.5" />}
            onClick={() => setMode('original')}
          >
            Original Only
          </Button>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <Button
            size="sm"
            variant="ghost"
            onClick={() => setZoom((z) => Math.max(0.5, Number((z - 0.25).toFixed(2))))}
            title="Zoom out"
          >
            <ZoomOut className="h-3.5 w-3.5" />
          </Button>
          <span className="text-xs font-mono text-[#D3C3B9] w-12 text-center">
            {Math.round(zoom * 100)}%
          </span>
          <Button
            size="sm"
            variant="ghost"
            onClick={() => setZoom((z) => Math.min(6, Number((z + 0.25).toFixed(2))))}
            title="Zoom in"
          >
            <ZoomIn className="h-3.5 w-3.5" />
          </Button>
          <Button size="sm" variant="ghost" icon={<RotateCcw className="h-3.5 w-3.5" />} onClick={resetView}>
            Reset
          </Button>
          <Button
            size="sm"
            variant="ghost"
            onClick={toggleFullscreen}
            title={fullscreen ? 'Exit fullscreen' : 'Fullscreen'}
          >
            {fullscreen ? <Minimize2 className="h-3.5 w-3.5" /> : <Maximize2 className="h-3.5 w-3.5" />}
          </Button>
        </div>
      </div>

      {/* Disclosure & Dimension Bar */}
      <div className="px-4 py-2 bg-[#161616] border-b border-[#D3C3B9]/10 flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex flex-wrap items-center gap-3">
          <span className="font-mono text-[#A79E9C]">
            ORIGINAL IMAGE: <strong className="text-[#F5F0EC]">{image.width}×{image.height}</strong>
          </span>
          {hasCompletedJob && job?.output_width && (
            <span className="font-mono text-[#A79E9C]">
              {outputLabel}: <strong className="text-[#B58863]">{job.output_width}×{job.output_height}</strong>
            </span>
          )}
        </div>
        {hasCompletedJob && (
          <div className="flex items-center gap-1.5 text-[11px] font-medium text-[#D3C3B9]">
            <ShieldCheck className="h-3.5 w-3.5 text-[#B58863]" />
            <span>{disclosureText}</span>
          </div>
        )}
      </div>

      {/* Viewport */}
      <div
        ref={viewportRef}
        className={`relative bg-[#101112] select-none overflow-hidden ${
          fullscreen ? 'flex-1' : 'h-[430px] sm:h-[520px]'
        }`}
        onPointerMove={handlePointerMoveViewport}
        onPointerUp={handlePointerUp}
        onPointerLeave={handlePointerUp}
      >
        {originalUrlState.loading && (
          <div className="absolute inset-0 flex items-center justify-center text-xs text-[#A79E9C]">
            Loading protected evidence image…
          </div>
        )}

        {(!hasCompletedJob || mode === 'original') && originalUrlState.url && (
          <div
            className="w-full h-full flex items-center justify-center cursor-grab active:cursor-grabbing"
            onPointerDown={handlePointerDownViewport}
          >
            <img
              src={originalUrlState.url}
              alt="Original CCTV evidence"
              draggable={false}
              style={transformStyle}
              className="max-h-full max-w-full object-contain pointer-events-none"
            />
            <div className="absolute top-3 left-3">
              <Badge tone="slate">ORIGINAL IMAGE</Badge>
            </div>
          </div>
        )}

        {hasCompletedJob && mode === 'slider' && originalUrlState.url && processedUrlState.url && (
          <div
            className="relative w-full h-full cursor-grab active:cursor-grabbing"
            onPointerDown={handlePointerDownViewport}
          >
            {/* Processed Layer (Full right/base) */}
            <div className="absolute inset-0 flex items-center justify-center overflow-hidden">
              <img
                src={processedUrlState.url}
                alt={outputLabel}
                draggable={false}
                style={transformStyle}
                className="max-h-full max-w-full object-contain pointer-events-none"
              />
            </div>

            {/* Original Layer (Clipped Left) */}
            <div
              className="absolute inset-0 flex items-center justify-center overflow-hidden"
              style={{ clipPath: `inset(0 ${100 - sliderPos}% 0 0)` }}
            >
              <img
                src={originalUrlState.url}
                alt="Original CCTV evidence"
                draggable={false}
                style={transformStyle}
                className="max-h-full max-w-full object-contain pointer-events-none"
              />
            </div>

            {/* Labels */}
            <div className="absolute top-3 left-3 z-10 pointer-events-none">
              <Badge tone="slate">ORIGINAL IMAGE</Badge>
            </div>
            <div className="absolute top-3 right-3 z-10 pointer-events-none">
              <Badge tone="bronze">{outputLabel}</Badge>
            </div>

            {/* Draggable Divider */}
            <div
              role="slider"
              aria-label="Before and after comparison divider"
              aria-valuemin={2}
              aria-valuemax={98}
              aria-valuenow={Math.round(sliderPos)}
              tabIndex={0}
              onPointerDown={(e) => {
                e.stopPropagation();
                setDraggingSlider(true);
              }}
              style={{ left: `${sliderPos}%` }}
              className="absolute inset-y-0 w-0.5 bg-[#B58863] z-20 cursor-ew-resize"
            >
              <div className="absolute top-1/2 -translate-x-1/2 -translate-y-1/2 h-9 w-9 rounded-full bg-[#161616] border-2 border-[#B58863] flex items-center justify-center shadow-lg">
                <SlidersHorizontal className="h-4 w-4 text-[#F5F0EC]" />
              </div>
            </div>
          </div>
        )}

        {hasCompletedJob && mode === 'side-by-side' && originalUrlState.url && processedUrlState.url && (
          <div
            className="grid grid-cols-1 md:grid-cols-2 h-full divide-y md:divide-y-0 md:divide-x divide-[#D3C3B9]/15 cursor-grab active:cursor-grabbing"
            onPointerDown={handlePointerDownViewport}
          >
            <div className="relative flex items-center justify-center overflow-hidden p-2">
              <img
                src={originalUrlState.url}
                alt="Original CCTV evidence"
                draggable={false}
                style={transformStyle}
                className="max-h-full max-w-full object-contain pointer-events-none"
              />
              <div className="absolute top-3 left-3">
                <Badge tone="slate">ORIGINAL IMAGE</Badge>
              </div>
            </div>
            <div className="relative flex items-center justify-center overflow-hidden p-2">
              <img
                src={processedUrlState.url}
                alt={outputLabel}
                draggable={false}
                style={transformStyle}
                className="max-h-full max-w-full object-contain pointer-events-none"
              />
              <div className="absolute top-3 left-3">
                <Badge tone="bronze">{outputLabel}</Badge>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Footer Actions */}
      <div className="px-4 py-3 border-t border-[#D3C3B9]/12 bg-[#1A1D1F] flex flex-wrap items-center justify-between gap-3">
        <span className="text-[11px] font-mono text-[#A79E9C] truncate max-w-xs sm:max-w-md">
          SHA-256: {image.sha256_hash}
        </span>
        <div className="flex flex-wrap items-center gap-2">
          <Button size="sm" variant="secondary" icon={<FolderPlus className="h-3.5 w-3.5" />} onClick={onAttachToInvestigation}>
            Attach to Investigation
          </Button>
          <Button size="sm" variant="secondary" icon={<Download className="h-3.5 w-3.5" />} onClick={handleDownloadOriginal}>
            Original
          </Button>
          {hasCompletedJob && (
            <Button size="sm" icon={<Download className="h-3.5 w-3.5" />} onClick={handleDownloadProcessed}>
              Download Processed
            </Button>
          )}
        </div>
      </div>
    </div>
  );
};
