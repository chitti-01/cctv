import React from 'react';

interface CardProps {
  children: React.ReactNode;
  className?: string;
}

export const Card: React.FC<CardProps> = ({ children, className = '' }) => (
  <div className={`institutional-surface rounded-xl ${className}`}>{children}</div>
);

type BadgeTone = 'neutral' | 'bronze' | 'slate' | 'success' | 'warning' | 'danger' | 'info';

const toneClasses: Record<BadgeTone, string> = {
  neutral: 'bg-[#3D4D55]/35 text-[#D3C3B9] border-[#D3C3B9]/15',
  bronze: 'bg-[#B58863]/20 text-[#D3C3B9] border-[#B58863]/40',
  slate: 'bg-[#3D4D55]/60 text-[#F5F0EC] border-[#D3C3B9]/20',
  success: 'bg-emerald-950/70 text-emerald-300 border-emerald-600/35',
  warning: 'bg-amber-950/70 text-amber-300 border-amber-600/35',
  danger: 'bg-rose-950/70 text-rose-300 border-rose-600/35',
  info: 'bg-sky-950/70 text-sky-300 border-sky-600/35',
};

export const Badge: React.FC<{ children: React.ReactNode; tone?: BadgeTone; className?: string }> = ({
  children,
  tone = 'neutral',
  className = '',
}) => (
  <span
    className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium tracking-wide uppercase ${toneClasses[tone]} ${className}`}
  >
    {children}
  </span>
);

export function statusTone(status: string): BadgeTone {
  switch (status.toLowerCase()) {
    case 'completed':
    case 'resolved':
    case 'active':
      return 'success';
    case 'processing':
    case 'under_review':
    case 'open':
      return 'bronze';
    case 'queued':
    case 'pending':
    case 'uploaded':
      return 'info';
    case 'failed':
    case 'critical':
      return 'danger';
    case 'cancelled':
    case 'closed':
    case 'high':
      return 'warning';
    default:
      return 'neutral';
  }
}
