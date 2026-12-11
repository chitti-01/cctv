import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { AlertCircle, Shield, ShieldOff } from 'lucide-react';
import { apiRequest, ApiError } from '../../api/client';
import { Button } from '../../components/ui/Button';
import { Input } from '../../components/ui/FormFields';
import { useToast } from '../../contexts/ToastContext';

export const RegisterPage: React.FC = () => {
  const navigate = useNavigate();
  const { notify } = useToast();
  const [allowed, setAllowed] = useState<boolean | null>(null);
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [badgeNumber, setBadgeNumber] = useState('');
  const [department, setDepartment] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    apiRequest<{ allow_self_registration: boolean }>('/auth/registration-status', { skipAuthRefresh: true })
      .then((res) => setAllowed(res.allow_self_registration))
      .catch(() => setAllowed(false));
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (password !== confirmPassword) {
      setError('Passwords do not match.');
      return;
    }
    setSubmitting(true);
    try {
      await apiRequest('/auth/register', {
        method: 'POST',
        body: JSON.stringify({
          full_name: fullName,
          email,
          badge_number: badgeNumber || null,
          department: department || null,
          password,
        }),
        skipAuthRefresh: true,
      });
      notify('Account created', 'You may now sign in with your institutional credentials.', 'success');
      navigate('/login');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Registration failed.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#161616] flex items-center justify-center p-4">
      <div className="w-full max-w-md space-y-6">
        <div className="text-center space-y-2">
          <div className="h-12 w-12 rounded-xl bg-gradient-to-br from-[#B58863] to-[#3D4D55] flex items-center justify-center mx-auto">
            <Shield className="h-6 w-6 text-[#161616]" />
          </div>
          <h1 className="text-2xl font-bold text-[#F5F0EC]">Personnel Registration</h1>
        </div>

        <div className="institutional-surface rounded-xl p-6 sm:p-8">
          {allowed === false ? (
            <div className="text-center space-y-4">
              <ShieldOff className="h-10 w-10 text-[#B58863] mx-auto" />
              <h2 className="text-base font-semibold text-[#F5F0EC]">Administrator-Controlled Onboarding</h2>
              <p className="text-sm text-[#A79E9C]">
                Self-registration is currently disabled for this institution. Contact your Super Administrator or
                Security Administrator to provision your account.
              </p>
              <Link to="/login" className="inline-block text-sm text-[#B58863] hover:underline">
                Return to Sign In
              </Link>
            </div>
          ) : (
            <>
              {error && (
                <div className="mb-4 flex items-start gap-2.5 rounded-lg border border-rose-500/35 bg-rose-950/40 px-3.5 py-2.5 text-xs text-rose-200">
                  <AlertCircle className="h-4 w-4 shrink-0 mt-0.5 text-rose-400" />
                  <span>{error}</span>
                </div>
              )}
              <form onSubmit={handleSubmit} className="space-y-4">
                <Input label="Full Name" value={fullName} onChange={(e) => setFullName(e.target.value)} required />
                <Input
                  label="Institutional Email"
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                />
                <div className="grid grid-cols-2 gap-3">
                  <Input
                    label="Badge / ID"
                    value={badgeNumber}
                    onChange={(e) => setBadgeNumber(e.target.value)}
                    placeholder="SEC-104"
                  />
                  <Input
                    label="Department"
                    value={department}
                    onChange={(e) => setDepartment(e.target.value)}
                    placeholder="Campus Patrol"
                  />
                </div>
                <Input
                  label="Password (min 10 chars, mixed case + digit)"
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />
                <Input
                  label="Confirm Password"
                  type="password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  required
                />
                <Button type="submit" className="w-full" loading={submitting} disabled={allowed === null}>
                  Create Officer Account
                </Button>
                <div className="text-center pt-2">
                  <Link to="/login" className="text-xs text-[#D3C3B9] hover:text-[#B58863]">
                    Already registered? Sign In
                  </Link>
                </div>
              </form>
            </>
          )}
        </div>
      </div>
    </div>
  );
};
