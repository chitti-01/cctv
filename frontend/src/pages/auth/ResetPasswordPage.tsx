import React, { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { AlertCircle, KeyRound, Shield } from 'lucide-react';
import { apiRequest, ApiError } from '../../api/client';
import { Button } from '../../components/ui/Button';
import { Input } from '../../components/ui/FormFields';
import { useToast } from '../../contexts/ToastContext';

export const ResetPasswordPage: React.FC = () => {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const { notify } = useToast();
  const [token, setToken] = useState(params.get('token') || '');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (newPassword !== confirmPassword) {
      setError('Passwords do not match.');
      return;
    }
    setLoading(true);
    try {
      await apiRequest('/auth/reset-password', {
        method: 'POST',
        body: JSON.stringify({ token: token.trim(), new_password: newPassword }),
        skipAuthRefresh: true,
      });
      notify('Password updated', 'Your password has been reset. Please sign in.', 'success');
      navigate('/login');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to reset password.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#161616] flex items-center justify-center p-4">
      <div className="w-full max-w-md space-y-6">
        <div className="text-center space-y-2">
          <div className="h-12 w-12 rounded-xl bg-gradient-to-br from-[#B58863] to-[#3D4D55] flex items-center justify-center mx-auto">
            <Shield className="h-6 w-6 text-[#161616]" />
          </div>
          <h1 className="text-2xl font-bold text-[#F5F0EC]">Set New Password</h1>
        </div>

        <div className="institutional-surface rounded-xl p-6 sm:p-8">
          {error && (
            <div className="mb-4 flex items-start gap-2.5 rounded-lg border border-rose-500/35 bg-rose-950/40 px-3.5 py-2.5 text-xs text-rose-200">
              <AlertCircle className="h-4 w-4 shrink-0 mt-0.5 text-rose-400" />
              <span>{error}</span>
            </div>
          )}
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="flex items-center gap-2 text-xs text-[#A79E9C] pb-1">
              <KeyRound className="h-4 w-4 text-[#B58863]" />
              <span>Minimum 10 characters with uppercase, lowercase, and a digit.</span>
            </div>
            <Input
              label="Reset Token"
              value={token}
              onChange={(e) => setToken(e.target.value)}
              placeholder="Paste reset token"
              required
            />
            <Input
              label="New Password"
              type="password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              required
            />
            <Input
              label="Confirm New Password"
              type="password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              required
            />
            <Button type="submit" className="w-full" loading={loading}>
              Reset Password
            </Button>
            <div className="text-center pt-2">
              <Link to="/login" className="text-xs text-[#A79E9C] hover:text-[#F5F0EC]">
                Return to Sign In
              </Link>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
};
