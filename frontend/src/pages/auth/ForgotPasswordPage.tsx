import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { CheckCircle2, Mail, Shield } from 'lucide-react';
import { apiRequest, ApiError } from '../../api/client';
import { Button } from '../../components/ui/Button';
import { Input } from '../../components/ui/FormFields';

export const ForgotPasswordPage: React.FC = () => {
  const [email, setEmail] = useState('');
  const [submitted, setSubmitted] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await apiRequest('/auth/forgot-password', {
        method: 'POST',
        body: JSON.stringify({ email: email.trim() }),
        skipAuthRefresh: true,
      });
      setSubmitted(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to process request.');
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
          <h1 className="text-2xl font-bold text-[#F5F0EC]">Reset Account Access</h1>
        </div>

        <div className="institutional-surface rounded-xl p-6 sm:p-8">
          {submitted ? (
            <div className="text-center space-y-4">
              <CheckCircle2 className="h-10 w-10 text-emerald-400 mx-auto" />
              <p className="text-sm text-[#D3C3B9]">
                If an active institutional account matches <span className="text-[#F5F0EC] font-medium">{email}</span>,
                reset instructions have been issued. Check with your security operations administrator or server console
                in development mode.
              </p>
              <Link to="/reset-password" className="block text-sm text-[#B58863] hover:underline">
                Enter Reset Token
              </Link>
              <Link to="/login" className="block text-xs text-[#A79E9C] hover:text-[#F5F0EC]">
                Return to Sign In
              </Link>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="space-y-4">
              <div className="flex items-center gap-2 text-sm text-[#D3C3B9] pb-2">
                <Mail className="h-4 w-4 text-[#B58863]" />
                <span>Enter your registered institutional email.</span>
              </div>
              {error && <p className="text-xs text-rose-400">{error}</p>}
              <Input
                label="Institutional Email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
              <Button type="submit" className="w-full" loading={loading}>
                Request Password Reset
              </Button>
              <div className="text-center pt-2">
                <Link to="/login" className="text-xs text-[#A79E9C] hover:text-[#F5F0EC]">
                  Back to Sign In
                </Link>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  );
};
