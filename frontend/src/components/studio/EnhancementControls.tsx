import React from 'react';
import { ShieldAlert, Sparkles } from 'lucide-react';
import type { ProcessingParameters, ProviderInfo } from '../../types';
import { Button } from '../ui/Button';
import { ModelSelector } from './ModelSelector';

interface EnhancementControlsProps {
  params: ProcessingParameters;
  onChange: (next: ProcessingParameters) => void;
  providers: ProviderInfo[];
  activeProvider: ProviderInfo | null;
  switchingProvider: boolean;
  onSelectProvider: (provider: ProviderInfo) => void;
  onRefreshProviders?: () => void;
  onProcess: () => void;
  disabled: boolean;
  processing: boolean;
}

export const EnhancementControls: React.FC<EnhancementControlsProps> = ({
  params,
  onChange,
  providers,
  activeProvider,
  switchingProvider,
  onSelectProvider,
  onRefreshProviders,
  onProcess,
  disabled,
  processing,
}) => {
  const isLocal = Boolean(activeProvider?.is_local_cv);

  const sliderRow = (
    label: string,
    hint: string,
    key: 'sharpen' | 'denoise' | 'deblur' | 'contrast' | 'brightness',
    min: number,
    max: number,
    step: number
  ) => (
    <div className="space-y-1">
      <div className="flex items-center justify-between text-xs">
        <span className="text-[#F5F0EC] font-medium">{label}</span>
        <span className="font-mono text-[#D3C3B9]">
          {params[key] > 0 && (key === 'contrast' || key === 'brightness')
            ? `+${params[key].toFixed(2)}`
            : params[key].toFixed(2)}
        </span>
      </div>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={params[key]}
        disabled={params.auto_enhance}
        onChange={(e) => onChange({ ...params, [key]: parseFloat(e.target.value) })}
        className="w-full accent-[#B58863] disabled:opacity-45 cursor-pointer"
      />
      <p className="text-[11px] text-[#A79E9C]">{hint}</p>
    </div>
  );

  const processDisabled =
    disabled ||
    switchingProvider ||
    !activeProvider ||
    !activeProvider.configured ||
    !activeProvider.available;

  return (
    <div className="space-y-5">
      <ModelSelector
        providers={providers}
        switching={switchingProvider}
        onSelect={onSelectProvider}
        onRefresh={onRefreshProviders}
      />

      {/* Model-Specific Controls */}
      {activeProvider && isLocal && (
        <>
          <div className="space-y-2 pt-3 border-t border-[#D3C3B9]/12">
            <span className="block text-xs font-medium uppercase tracking-wider text-[#D3C3B9]">
              Resolution Upscaling (Lanczos4)
            </span>
            <div className="grid grid-cols-3 gap-2">
              {([1, 2, 4] as const).map((factor) => (
                <button
                  key={factor}
                  type="button"
                  onClick={() => onChange({ ...params, upscale_factor: factor })}
                  className={`py-2 rounded-lg text-xs font-semibold border transition-colors cursor-pointer ${
                    params.upscale_factor === factor
                      ? 'bg-[#B58863] text-[#161616] border-[#B58863]'
                      : 'bg-[#161616] text-[#D3C3B9] border-[#D3C3B9]/18 hover:border-[#B58863]/50'
                  }`}
                >
                  {factor === 1 ? '1x (Native)' : `${factor}x`}
                </button>
              ))}
            </div>
          </div>

          <div className="rounded-lg bg-[#161616] border border-[#D3C3B9]/15 p-3 space-y-2">
            <label className="flex items-center justify-between cursor-pointer">
              <span className="flex items-center gap-2 text-xs font-semibold text-[#F5F0EC]">
                <Sparkles className="h-3.5 w-3.5 text-[#B58863]" />
                Automatic Enhancement
              </span>
              <input
                type="checkbox"
                checked={params.auto_enhance}
                onChange={(e) => onChange({ ...params, auto_enhance: e.target.checked })}
                className="h-4 w-4 accent-[#B58863]"
              />
            </label>
            <p className="text-[11px] text-[#A79E9C]">
              Analyzes frame luminance, contrast spread, and Laplacian sharpness automatically.
            </p>
          </div>

          <div className="space-y-3.5 pt-1">
            {sliderRow('Image Sharpening', 'Unsharp mask edge crispness (0.0 – 1.0)', 'sharpen', 0, 1, 0.05)}
            {sliderRow('Noise Reduction', 'Non-local means / bilateral grain suppression', 'denoise', 0, 1, 0.05)}
            {sliderRow('Blur Reduction', 'High-boost motion & lens blur compensation', 'deblur', 0, 1, 0.05)}
            {sliderRow('Contrast Adjustment', 'Tonal gain multiplier (-0.5 – +0.5)', 'contrast', -0.5, 0.5, 0.05)}
            {sliderRow('Brightness Adjustment', 'Exposure offset (-0.5 – +0.5)', 'brightness', -0.5, 0.5, 0.05)}

            <label className="flex items-center justify-between pt-2 border-t border-[#D3C3B9]/10 cursor-pointer">
              <div>
                <span className="block text-xs font-medium text-[#F5F0EC]">Low-Light Image Restoration</span>
                <span className="block text-[11px] text-[#A79E9C]">
                  CLAHE luminance equalization + compression smoothing
                </span>
              </div>
              <input
                type="checkbox"
                checked={params.restoration}
                disabled={params.auto_enhance}
                onChange={(e) => onChange({ ...params, restoration: e.target.checked })}
                className="h-4 w-4 accent-[#B58863] disabled:opacity-45"
              />
            </label>
          </div>
        </>
      )}

      {activeProvider && !isLocal && (
        <div className="space-y-4 pt-3 border-t border-[#D3C3B9]/12">
          <div className="rounded-lg bg-[#161616] border border-amber-500/25 p-2.5 text-[11px] text-[#D3C3B9] flex items-start gap-2">
            <ShieldAlert className="h-4 w-4 text-[#B58863] shrink-0 mt-0.5" />
            <span>
              External AI output is labeled <strong>GENERATIVE AI RECONSTRUCTION — NOT VERIFIED EVIDENCE</strong>.
            </span>
          </div>

          {activeProvider.supports_upscale_factor && (
            <div className="space-y-2">
              <span className="block text-xs font-medium uppercase tracking-wider text-[#D3C3B9]">
                Upscale Factor
              </span>
              <div className="grid grid-cols-2 gap-2">
                {([2, 4] as const).map((factor) => (
                  <button
                    key={factor}
                    type="button"
                    onClick={() => onChange({ ...params, upscale_factor: factor })}
                    className={`py-2 rounded-lg text-xs font-semibold border transition-colors cursor-pointer ${
                      (params.upscale_factor === 1 ? 2 : params.upscale_factor) === factor
                        ? 'bg-[#B58863] text-[#161616] border-[#B58863]'
                        : 'bg-[#161616] text-[#D3C3B9] border-[#D3C3B9]/18'
                    }`}
                  >
                    {factor}x Upscale
                  </button>
                ))}
              </div>
            </div>
          )}

          {activeProvider.supports_prompt && (
            <div className="space-y-1.5">
              <label className="block text-xs font-medium uppercase tracking-wider text-[#D3C3B9]">
                Guidance Prompt (Optional)
              </label>
              <textarea
                rows={3}
                value={params.prompt || ''}
                onChange={(e) => onChange({ ...params, prompt: e.target.value })}
                placeholder="Defaults to neutral CCTV clarity preservation prompt if left blank."
                className="w-full rounded-lg bg-[#161616] border border-[#D3C3B9]/18 px-3 py-2 text-xs text-[#F5F0EC] placeholder-[#A79E9C]/60 focus:outline-none focus:border-[#B58863]"
              />
            </div>
          )}

          {activeProvider.supports_creativity && (
            <div className="space-y-1">
              <div className="flex justify-between text-xs">
                <span className="text-[#F5F0EC] font-medium">Creativity</span>
                <span className="font-mono text-[#D3C3B9]">{(params.creativity ?? 0.2).toFixed(2)}</span>
              </div>
              <input
                type="range"
                min={activeProvider.model_name === 'conservative-upscaler' ? 0.2 : 0.1}
                max={0.5}
                step={0.05}
                value={params.creativity ?? 0.2}
                onChange={(e) => onChange({ ...params, creativity: parseFloat(e.target.value) })}
                className="w-full accent-[#B58863] cursor-pointer"
              />
              <p className="text-[11px] text-[#A79E9C]">Lower values stay closer to the original frame.</p>
            </div>
          )}

          {activeProvider.supports_face_enhance && (
            <label className="flex items-start justify-between gap-3 rounded-lg bg-[#161616] border border-[#D3C3B9]/15 p-3 cursor-pointer">
              <div>
                <span className="block text-xs font-medium text-[#F5F0EC]">GFPGAN Face Enhance</span>
                <span className="block text-[11px] text-[#A79E9C]">
                  Disabled by default (false) to preserve original facial evidence without generative substitution.
                </span>
              </div>
              <input
                type="checkbox"
                checked={Boolean(params.face_enhance)}
                onChange={(e) => onChange({ ...params, face_enhance: e.target.checked })}
                className="h-4 w-4 accent-[#B58863] mt-0.5"
              />
            </label>
          )}
        </div>
      )}

      <Button className="w-full" size="lg" onClick={onProcess} disabled={processDisabled} loading={processing}>
        {activeProvider ? `Process with ${activeProvider.display_name}` : 'Select an Active Engine'}
      </Button>
    </div>
  );
};
