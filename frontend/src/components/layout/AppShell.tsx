import React, { useState } from 'react';
import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom';
import {
  FolderKanban,
  History,
  Images,
  LayoutDashboard,
  LogOut,
  Menu,
  Shield,
  SlidersHorizontal,
  UserCog,
  X,
} from 'lucide-react';
import { useAuth } from '../../contexts/AuthContext';
import { Badge } from '../ui/Badge';

export const AppShell: React.FC = () => {
  const { user, logout, isAdmin } = useAuth();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);

  const navItems = [
    { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { to: '/studio', label: 'Enhancement Studio', icon: SlidersHorizontal },
    { to: '/investigations', label: 'Investigations', icon: FolderKanban },
    { to: '/library', label: 'Image Library', icon: Images },
    { to: '/history', label: 'Processing History', icon: History },
  ];

  if (isAdmin) {
    navItems.push({ to: '/admin', label: 'Administration', icon: UserCog });
  }

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  const SidebarContent = (
    <div className="flex flex-col h-full">
      <Link
        to="/dashboard"
        onClick={() => setMobileOpen(false)}
        className="flex items-center gap-3 px-5 py-5 border-b border-[#D3C3B9]/12"
      >
        <div className="h-9 w-9 rounded-lg bg-gradient-to-br from-[#B58863] to-[#3D4D55] flex items-center justify-center shadow-inner">
          <Shield className="h-5 w-5 text-[#161616]" />
        </div>
        <div>
          <span className="block font-heading text-base font-bold tracking-tight text-[#F5F0EC]">
            AegisSight
          </span>
          <span className="block text-[10px] uppercase tracking-[0.16em] text-[#A79E9C]">
            Campus Security Forensics
          </span>
        </div>
      </Link>

      <nav className="flex-1 px-3 py-5 space-y-1 overflow-y-auto">
        {navItems.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3.5 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                  isActive
                    ? 'bg-[#B58863]/18 text-[#F5F0EC] border border-[#B58863]/40'
                    : 'text-[#A79E9C] hover:text-[#F5F0EC] hover:bg-[#3D4D55]/35 border border-transparent'
                }`
              }
            >
              <Icon className="h-4 w-4 text-[#B58863]" />
              <span>{item.label}</span>
            </NavLink>
          );
        })}
      </nav>

      <div className="p-4 border-t border-[#D3C3B9]/12 bg-[#161616]/40">
        <div className="mb-3">
          <p className="text-sm font-semibold text-[#F5F0EC] truncate">{user?.full_name}</p>
          <p className="text-xs text-[#A79E9C] truncate">{user?.email}</p>
          <div className="mt-2 flex items-center gap-2">
            <Badge tone="bronze">{user?.role_display_name}</Badge>
            {user?.badge_number && (
              <span className="text-[11px] font-mono text-[#A79E9C]">#{user.badge_number}</span>
            )}
          </div>
        </div>
        <button
          type="button"
          onClick={handleLogout}
          className="w-full flex items-center justify-center gap-2 rounded-lg border border-[#D3C3B9]/15 bg-[#1E2326] px-3 py-2 text-xs font-medium text-[#D3C3B9] hover:bg-[#3D4D55]/60 hover:text-[#F5F0EC] transition-colors cursor-pointer"
        >
          <LogOut className="h-3.5 w-3.5" />
          Sign Out
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-[#161616] text-[#F5F0EC] flex">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block w-64 shrink-0 border-r border-[#D3C3B9]/12 bg-[#1A1D1F] sticky top-0 h-screen">
        {SidebarContent}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="fixed inset-0 bg-black/70" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-10 w-72 max-w-[85vw] bg-[#1A1D1F] border-r border-[#D3C3B9]/15 h-full">
            <button
              type="button"
              onClick={() => setMobileOpen(false)}
              className="absolute top-4 right-4 text-[#A79E9C] hover:text-[#F5F0EC]"
              aria-label="Close navigation"
            >
              <X className="h-5 w-5" />
            </button>
            {SidebarContent}
          </aside>
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="lg:hidden flex items-center justify-between px-4 py-3 border-b border-[#D3C3B9]/12 bg-[#1A1D1F] sticky top-0 z-30">
          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="p-1.5 rounded-lg text-[#D3C3B9] hover:bg-[#3D4D55]/40"
              aria-label="Open navigation"
            >
              <Menu className="h-5 w-5" />
            </button>
            <span className="font-heading text-sm font-bold text-[#F5F0EC]">AegisSight</span>
          </div>
          <Badge tone="bronze">{user?.role_display_name}</Badge>
        </header>

        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-[1600px] w-full mx-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
};
