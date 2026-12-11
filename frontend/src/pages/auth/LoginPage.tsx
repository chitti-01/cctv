import React, { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { AlertCircle, Lock, Shield } from 'lucide-react';
import { apiRequest, ApiError } from '../../api/client';
import { useAuth } from '../../contexts/AuthContext';
import { Button } from '../../components/ui/Button';
import { Input } from '../../components/ui/FormFields';

export const LoginPage: React.FC = () => {
  const { login, user } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [selfRegEnabled, setSelfRegEnabled] = useState(false);

  const from = (location.state as { from?: string } | null)?.from || '/dashboard';

  useEffect(() => {
    if (user) {
      navigate(from, { replace: true });
    }
  }, [user, navigate, from]);

  useEffect(() => {
    apiRequest<{ allow_self_registration: boolean }>('/auth/registration-status', { skipAuthRefresh: true })
      .then((res) => setSelfRegEnabled(res.allow_self_registration))
      .catch(() => setSelfRegEnabled(false));
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!email.trim() || !password) {
      setError('Enter both your institutional email address and password.');
      return;
    }
    setSubmitting(true);
    try {
      await login(email.trim(), password);
      navigate(from, { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to sign in. Check your credentials.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#161616] flex items-center justify-center p-4">
      <div className="w-full max-w-md space-y-6">
        <div className="text-center space-y-2">
          <div className="h-12 w-12 rounded-xl bg-gradient-to-br from-[#B58863] to-[#3D4D55] flex items-center justify-center mx-auto shadow-lg">
            <Shield className="h-6 w-6 text-[#161616]" />
          </div>
          <h1 className="text-2xl font-bold text-[#F5F0EC]">AegisSight</h1>
          <p className="text-sm text-[#A79E9C]">
            Institutional CCTV Image Enhancement &amp; Investigation Platform
          </p>
        </div>

        <div className="institutional-surface rounded-xl p-6 sm:p-8">
          <div className="flex items-center gap-2 mb-5 pb-4 border-b border-[#D3C3B9]/12">
            <Lock className="h-4 w-4 text-[#B58863]" />
            <h2 className="text-base font-semibold text-[#F5F0EC]">Authorized Personnel Sign In</h2>
          </div>

          {error && (
            <div className="mb-4 flex items-start gap-2.5 rounded-lg border border-rose-500/35 bg-rose-950/40 px-3.5 py-2.5 text-xs text-rose-200">
              <AlertCircle className="h-4 w-4 shrink-0 mt-0.5 text-rose-400" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <Input
              label="Institutional Email"
              type="email"
              autoComplete="email"
              placeholder="officer@university.edu"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
            <Input
              label="Password"
              type="password"
              autoComplete="current-password"
              placeholder="••••••••••••"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />

            <div className="flex items-center justify-between text-xs pt-1">
              <Link to="/forgot-password" className="text-[#D3C3B9] hover:text-[#B58863] transition-colors">
                Forgot password?
              </Link>
              {selfRegEnabled && (
                <Link to="/register" className="text-[#B58863] hover:underline">
                  Request / Register Account
                </Link>
              )}
            </div>

            <Button type="submit" className="w-full" size="lg" loading={submitting}>
              Sign In to Workspace
            </Button>
          </form>

          {!selfRegEnabled && (
            <p className="mt-5 text-[11px] text-[#A79E9C] text-center border-t border-[#D3C3B9]/10 pt-4">
              Personnel accounts are provisioned by your institution&apos;s Security Administrator.
            </p>
          )}
        </div>
      </div>
    </div>
  );
};
