import React from 'react';

interface InputProps extends React.InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  error?: string;
}

export const Input: React.FC<InputProps> = ({ label, error, className = '', id, ...rest }) => {
  const inputId = id || (label ? label.toLowerCase().replace(/\s+/g, '-') : undefined);
  return (
    <div className="space-y-1.5">
      {label && (
        <label htmlFor={inputId} className="block text-xs font-medium uppercase tracking-wider text-[#D3C3B9]">
          {label}
        </label>
      )}
      <input
        id={inputId}
        className={`w-full rounded-lg bg-[#161616] border border-[#D3C3B9]/18 px-3.5 py-2 text-sm text-[#F5F0EC] placeholder-[#A79E9C]/60 focus:outline-none focus:border-[#B58863] focus:ring-1 focus:ring-[#B58863]/50 transition-colors ${className}`}
        {...rest}
      />
      {error && <p className="text-xs text-rose-400">{error}</p>}
    </div>
  );
};

interface SelectProps extends React.SelectHTMLAttributes<HTMLSelectElement> {
  label?: string;
  error?: string;
}

export const Select: React.FC<SelectProps> = ({ label, error, className = '', id, children, ...rest }) => {
  const selectId = id || (label ? label.toLowerCase().replace(/\s+/g, '-') : undefined);
  return (
    <div className="space-y-1.5">
      {label && (
        <label htmlFor={selectId} className="block text-xs font-medium uppercase tracking-wider text-[#D3C3B9]">
          {label}
        </label>
      )}
      <select
        id={selectId}
        className={`w-full rounded-lg bg-[#161616] border border-[#D3C3B9]/18 px-3 py-2 text-sm text-[#F5F0EC] focus:outline-none focus:border-[#B58863] focus:ring-1 focus:ring-[#B58863]/50 transition-colors ${className}`}
        {...rest}
      >
        {children}
      </select>
      {error && <p className="text-xs text-rose-400">{error}</p>}
    </div>
  );
};

interface TextareaProps extends React.TextareaHTMLAttributes<HTMLTextAreaElement> {
  label?: string;
  error?: string;
}

export const Textarea: React.FC<TextareaProps> = ({ label, error, className = '', id, ...rest }) => {
  const textId = id || (label ? label.toLowerCase().replace(/\s+/g, '-') : undefined);
  return (
    <div className="space-y-1.5">
      {label && (
        <label htmlFor={textId} className="block text-xs font-medium uppercase tracking-wider text-[#D3C3B9]">
          {label}
        </label>
      )}
      <textarea
        id={textId}
        className={`w-full rounded-lg bg-[#161616] border border-[#D3C3B9]/18 px-3.5 py-2 text-sm text-[#F5F0EC] placeholder-[#A79E9C]/60 focus:outline-none focus:border-[#B58863] focus:ring-1 focus:ring-[#B58863]/50 transition-colors ${className}`}
        {...rest}
      />
      {error && <p className="text-xs text-rose-400">{error}</p>}
    </div>
  );
};
