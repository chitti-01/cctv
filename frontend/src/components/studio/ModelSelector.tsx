import React from 'react';
import { AlertTriangle, Ban, CheckCircle2, Cpu, RefreshCw, Server, ShieldAlert } from 'lucide-react';
import type { ProviderInfo } from '../../types';
import { Badge } from '../ui/Badge';

interface ModelSelectorProps {
  providers: ProviderInfo[];
  switching: boolean;
  onSelect: (provider: ProviderInfo) => void;
  onRefresh?: () => void;
}

const GROUP_ORDER = ['Local', 'Stability AI', 'Replicate', 'NVIDIA'];

function deploymentLabel(p: ProviderInfo): string {
  if (p.deployment_type === 'local') return 'Local';
  if (p.deployment_type === 'self_hosted') return 'Self-Hosted NIM';
  return 'Hosted API';
}

function availabilityLabel(p: ProviderInfo): string {
  if (p.active) return 'ACTIVE';
  if (!p.selectable) {
    if (p.model_category === 'license_restricted') return 'License Blocked';
    if (p.model_category === 'hosted_preview_demo_only') return 'Demo Input Only';
    if (p.model_category === 'self_hosted_image_editing') return 'Requires Deployment';
    return 'Not Supported';
  }
  return p.available ? 'Available' : 'Unavailable';
}

export const ModelSelector: React.FC<ModelSelectorProps> = ({
  providers,
  switching,
  onSelect,
  onRefresh,
}) => {
  const activeProvider = providers.find((p) => p.active) || null;

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Cpu className="h-4 w-4 text-[#B58863]" />
          <span className="text-xs font-semibold uppercase tracking-wider text-[#D3C3B9]">
            Active Engine (Single Selection)
          </span>
        </div>
        <div className="flex items-center gap-1.5">
          {onRefresh && (
            <button
              type="button"
              onClick={onRefresh}
              className="p-1 rounded text-[#A79E9C] hover:text-[#F5F0EC] hover:bg-[#3D4D55]/40 transition-colors cursor-pointer"
              title="Refresh provider status"
            >
              <RefreshCw className="h-3.5 w-3.5" />
            </button>
          )}
          {activeProvider && (
            <Badge tone={activeProvider.available ? 'bronze' : 'warning'}>
              {activeProvider.display_name}
            </Badge>
          )}
        </div>
      </div>

      {activeProvider && !activeProvider.available && (
        <div className="rounded-lg border border-amber-500/35 bg-amber-950/35 px-3 py-2.5 text-xs text-amber-200 flex items-start gap-2">
          <AlertTriangle className="h-4 w-4 shrink-0 text-amber-400 mt-0.5" />
          <div>
            <p className="font-semibold">Selected provider unavailable</p>
            <p className="text-amber-200/80 mt-0.5">
              {activeProvider.unavailable_reason || 'Missing required API credentials or AI providers disabled.'}
            </p>
          </div>
        </div>
      )}

      <div className="space-y-3">
        {GROUP_ORDER.map((group) => {
          const items = providers.filter((p) => p.group_label === group);
          if (items.length === 0) return null;

          return (
            <div key={group} className="space-y-1.5">
              <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-[#A79E9C]">
                {group}
              </p>
              <div className="space-y-1.5">
                {items.map((p) => {
                  const isActive = p.active;
                  const isDisabled = switching || !p.selectable;

                  return (
                    <button
                      key={p.id}
                      type="button"
                      disabled={isDisabled}
                      onClick={() => {
                        if (p.selectable) onSelect(p);
                      }}
                      aria-pressed={isActive}
                      className={`w-full text-left rounded-lg border p-2.5 transition-colors ${
                        !p.selectable
                          ? 'bg-[#161616]/50 border-[#D3C3B9]/10 opacity-70 cursor-not-allowed'
                          : isActive
                          ? 'bg-[#B58863]/16 border-[#B58863] shadow-sm cursor-pointer'
                          : 'bg-[#161616] border-[#D3C3B9]/14 hover:border-[#D3C3B9]/35 cursor-pointer'
                      } disabled:cursor-not-allowed`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5">
                            <span
                              className={`h-3 w-3 rounded-full border flex items-center justify-center shrink-0 ${
                                !p.selectable
                                  ? 'border-[#A79E9C]/35 bg-[#1E2326]'
                                  : isActive
                                  ? 'border-[#B58863] bg-[#B58863]'
                                  : 'border-[#A79E9C]/60'
                              }`}
                            >
                              {isActive && <span className="h-1.5 w-1.5 rounded-full bg-[#161616]" />}
                            </span>
                            <span className="text-xs font-semibold text-[#F5F0EC] truncate">
                              {p.display_name}
                            </span>
                          </div>
                          <p className="text-[10px] font-mono text-[#A79E9C] mt-0.5 pl-4.5 truncate">
                            {p.provider_name} / {p.model_name}
                          </p>
                        </div>

                        <div className="flex flex-col items-end gap-1 shrink-0">
                          {!p.selectable ? (
                            <span
                              className={`inline-flex items-center gap-1 text-[10px] font-medium px-1.5 py-0.5 rounded border ${
                                p.model_category === 'license_restricted'
                                  ? 'bg-rose-950/60 text-rose-300 border-rose-500/35'
                                  : p.model_category === 'hosted_preview_demo_only'
                                  ? 'bg-amber-950/60 text-amber-300 border-amber-500/35'
                                  : 'bg-[#1E2326] text-[#A79E9C] border-[#D3C3B9]/15'
                              }`}
                            >
                              {p.model_category === 'license_restricted' ? (
                                <>
                                  <Ban className="h-2.5 w-2.5" /> License Blocked
                                </>
                              ) : p.model_category === 'hosted_preview_demo_only' ? (
                                <>
                                  <AlertTriangle className="h-2.5 w-2.5" /> Preview Demo Only
                                </>
                              ) : p.model_category === 'self_hosted_image_editing' ? (
                                <>
                                  <Server className="h-2.5 w-2.5" /> Self-Hosted Only
                                </>
                              ) : (
                                <>
                                  <Ban className="h-2.5 w-2.5" /> Generation Only
                                </>
                              )}
                            </span>
                          ) : (
                            <span
                              className={`inline-flex items-center gap-1 text-[10px] font-medium px-1.5 py-0.5 rounded border ${
                                p.configured
                                  ? 'bg-emerald-950/60 text-emerald-300 border-emerald-600/35'
                                  : p.credentials_configured
                                  ? 'bg-amber-950/60 text-amber-300 border-amber-500/35'
                                  : 'bg-rose-950/50 text-rose-300 border-rose-500/30'
                              }`}
                            >
                              {p.configured ? (
                                <>
                                  <CheckCircle2 className="h-2.5 w-2.5" /> Configured
                                </>
                              ) : p.credentials_configured ? (
                                <>
                                  <AlertTriangle className="h-2.5 w-2.5" /> Key Set • Disabled
                                </>
                              ) : (
                                <>
                                  <ShieldAlert className="h-2.5 w-2.5" /> Missing Key
                                </>
                              )}
                            </span>
                          )}
                          <span className="text-[10px] text-[#A79E9C]">{availabilityLabel(p)}</span>
                        </div>
                      </div>

                      {/* Classification metadata badges */}
                      <div className="mt-1.5 flex flex-wrap gap-1 pl-4.5">
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-[#1E2326] border border-[#D3C3B9]/12 text-[#D3C3B9]">
                          {p.model_family}
                        </span>
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-[#1E2326] border border-[#D3C3B9]/12 text-[#A79E9C]">
                          {deploymentLabel(p)}
                        </span>
                        <span
                          className={`text-[10px] px-1.5 py-0.5 rounded border ${
                            p.supports_image_editing
                              ? 'bg-[#3D4D55]/35 border-[#D3C3B9]/15 text-[#D3C3B9]'
                              : 'bg-rose-950/35 border-rose-500/25 text-rose-300'
                          }`}
                        >
                          {p.supports_image_editing ? 'Image Editing' : 'No Image Editing'}
                        </span>
                        {p.license_name && (
                          <span
                            className={`text-[10px] px-1.5 py-0.5 rounded border ${
                              p.license_allowed_for_cctv === false
                                ? 'bg-rose-950/35 border-rose-500/25 text-rose-300'
                                : 'bg-[#1E2326] border-[#D3C3B9]/12 text-[#A79E9C]'
                            }`}
                          >
                            {p.license_name}
                          </span>
                        )}
                      </div>

                      <p className="text-[11px] text-[#A79E9C] mt-1.5 leading-snug">{p.description}</p>

                      {!p.selectable && p.unavailable_reason && (
                        <p className="text-[10px] text-amber-300/90 mt-1.5 bg-amber-950/25 border border-amber-500/20 rounded px-2 py-1">
                          {p.unavailable_reason}
                        </p>
                      )}
                    </button>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
