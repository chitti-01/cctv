import React from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { Loader2, ShieldAlert } from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';

export const ProtectedRoute: React.FC<{
  children: React.ReactNode;
  requiredPermission?: string;
}> = ({ children, requiredPermission }) => {
  const { user, loading, hasPermission } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="min-h-screen bg-[#161616] flex items-center justify-center">
        <div className="flex items-center gap-3 text-[#D3C3B9]">
          <Loader2 className="h-5 w-5 animate-spin text-[#B58863]" />
          <span className="text-sm font-medium">Verifying institutional session…</span>
        </div>
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }

  if (requiredPermission && !hasPermission(requiredPermission)) {
    return (
      <div className="min-h-[60vh] flex items-center justify-center p-6">
        <div className="institutional-surface rounded-xl p-8 max-w-md text-center">
          <ShieldAlert className="h-10 w-10 text-rose-400 mx-auto mb-3" />
          <h2 className="text-lg font-semibold text-[#F5F0EC]">Access Restricted</h2>
          <p className="text-sm text-[#A79E9C] mt-2">
            Your current role ({user.role_display_name}) does not hold authorization for this section.
          </p>
        </div>
      </div>
    );
  }

  return <>{children}</>;
};
