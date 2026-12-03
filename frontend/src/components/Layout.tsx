import { NavLink, Outlet, useNavigate } from "react-router";
import type { Session } from "../api/client";
import { useLogout } from "../api/queries";
import { ROLE_LABELS } from "../labels";
import { VIEWS } from "../views";

const link = ({ isActive }: { isActive: boolean }) =>
  `rounded-lg px-3 py-2 ${isActive ? "bg-blue-50 font-semibold text-blue-800" : "text-slate-600 hover:bg-slate-100"}`;

export function Layout({ session }: { session: Session }) {
  const logout = useLogout();
  const navigate = useNavigate();
  const { user } = session;

  return (
    <div className="min-h-screen md:grid md:grid-cols-[15rem_minmax(0,1fr)]">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:bg-white focus:p-2"
      >
        Zum Inhalt springen
      </a>
      <div className="grid grid-cols-[auto_minmax(0,1fr)] items-center gap-x-3 gap-y-2 border-b border-slate-200 bg-white p-3 md:flex md:flex-col md:items-stretch md:gap-4 md:border-r md:border-b-0 md:p-4">
        <p className="px-3 text-lg font-bold">QuotePilot</p>
        <nav
          aria-label="Hauptmenü"
          className="order-last col-span-2 grid grid-cols-3 gap-1 text-center text-sm md:order-none md:flex md:flex-col md:text-left md:text-base"
        >
          {VIEWS.map((view) => (
            <NavLink key={view.path} to={view.path} end className={link}>
              {view.title}
            </NavLink>
          ))}
          {user.roles.includes("admin") && (
            <NavLink to="/benutzer" className={link}>
              Benutzer
            </NavLink>
          )}
        </nav>
        <div className="justify-self-end px-3 text-right text-sm text-slate-600 md:mt-auto md:justify-self-auto md:text-left">
          <p className="font-medium text-slate-900">{user.display_name}</p>
          <p className="hidden md:block">
            {user.roles.map((role) => ROLE_LABELS[role]).join(", ")}
          </p>
          <button
            type="button"
            className="text-blue-800 underline md:mt-2"
            disabled={logout.isPending}
            onClick={() =>
              logout.mutate(session.csrf_token, { onSuccess: () => void navigate("/") })
            }
          >
            Abmelden
          </button>
          {logout.isError && (
            <p role="alert" className="mt-2 text-red-800">
              Abmelden fehlgeschlagen: {logout.error.message}
            </p>
          )}
        </div>
      </div>
      <main id="main" className="w-full max-w-6xl p-4 md:p-8">
        <Outlet />
      </main>
    </div>
  );
}
