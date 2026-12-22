"use client";

import {
  BookOpen, ChevronDown, ClipboardCheck, CreditCard, Eye, Flag, GraduationCap, LayoutDashboard, Library, LogOut, Megaphone, Menu, PanelLeftClose, PanelLeftOpen, Receipt, Settings, Shield, Sparkles, Target, Upload, UserCog, Users, UsersRound, X,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, type ReactNode, useCallback, useContext, useEffect, useState } from "react";

import { api, ApiError, isStaff, type User } from "@/lib/api";
import { JobTicker } from "./JobTicker";
import { Logo } from "./Logo";
import { Button, Card, cx, Spinner } from "./ui";

export { Logo };

const UserCtx = createContext<{ user: User; refresh: () => Promise<unknown> } | null>(null);
export const useUser = () => useContext(UserCtx)!;

/** Lets a page put content in the top bar, beside the Admin button (e.g. the dashboard's announcement strip). */
const HeaderSlotCtx = createContext<(node: ReactNode) => void>(() => {});
export function useHeaderSlot(node: ReactNode, deps: unknown[]) {
  const set = useContext(HeaderSlotCtx);
  useEffect(() => { set(node); return () => set(null); }, deps); // eslint-disable-line react-hooks/exhaustive-deps
}

type NavItem = { href: string; label: string; icon: typeof BookOpen; adminOnly?: boolean };
type NavGroup = { label: string; icon: typeof BookOpen; items: (NavItem | { label: string; icon: typeof BookOpen; soon: true })[] };

// Student menu from the client's Round 1 mockup. My attempts is reached from the dashboard's Recent Attempts.
const STUDENT_NAV: (NavItem | NavGroup)[] = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { label: "Learning Hub", icon: Library, items: [
    { href: "/courses", label: "Courses", icon: GraduationCap },
    { href: "/resources", label: "Resources", icon: BookOpen },
    { label: "Classes and Coaching", icon: UsersRound, soon: true },
  ] },
  { label: "Practice Hub", icon: Target, items: [
    { href: "/mock-tests", label: "Mock Test", icon: ClipboardCheck },
    { label: "Skill Mastery", icon: Sparkles, soon: true },
  ] },
];

const ADMIN_NAV: NavItem[] = [
  { href: "/admin", label: "Overview", icon: LayoutDashboard },
  { href: "/admin/students", label: "Students", icon: Users },
  { href: "/admin/review", label: "Review queue", icon: Flag },
  { href: "/admin/dialogues", label: "Dialogues", icon: BookOpen, adminOnly: true },
  { href: "/admin/mock-tests", label: "Mock tests", icon: ClipboardCheck, adminOnly: true },
  { href: "/admin/courses", label: "Courses", icon: GraduationCap },
  { href: "/admin/resources", label: "Resources", icon: Library, adminOnly: true },
  { href: "/admin/plans", label: "Plans and pricing", icon: CreditCard, adminOnly: true },
  { href: "/admin/payments", label: "Payments", icon: Receipt, adminOnly: true },
  { href: "/admin/announcements", label: "Announcements", icon: Megaphone, adminOnly: true },
  { href: "/admin/imports", label: "Import", icon: Upload, adminOnly: true },
  { href: "/admin/team", label: "Team", icon: UserCog, adminOnly: true },
  { href: "/admin/settings", label: "Settings", icon: Settings, adminOnly: true },
];

// Pages under /admin a teacher may open (the API enforces the same split).
const RAIL_KEY = "app-sidebar-collapsed";

const TEACHER_PATHS = ["/admin", "/admin/students", "/admin/review", "/admin/attempts", "/admin/courses"];
const teacherMayOpen = (path: string) =>
  TEACHER_PATHS.some((p) => path === p || (p !== "/admin" && path.startsWith(p + "/")));

export default function AppShell({ children, admin }: { children: ReactNode; admin?: boolean }) {
  const [user, setUser] = useState<User | null>(null);
  const [loadError, setLoadError] = useState("");
  const [open, setOpen] = useState(false);
  const [headerSlot, setHeaderSlot] = useState<ReactNode>(null);
  const [foldedGroups, setFoldedGroups] = useState<Set<string>>(new Set());
  // Desktop: the sidebar folds to a rail of icons (remembered on this device). Phones keep the slide-in menu.
  const [rail, setRail] = useState(() => {
    try { return typeof window !== "undefined" && localStorage.getItem(RAIL_KEY) === "1"; } catch { return false; }
  });
  const toggleRail = () => setRail((r) => {
    try { localStorage.setItem(RAIL_KEY, r ? "0" : "1"); } catch { /* storage unavailable */ }
    return !r;
  });
  const pathname = usePathname();
  const router = useRouter();

  const load = useCallback(() => api<User>("/me").then((u) => {
    if (admin && !isStaff(u)) { router.replace("/dashboard"); return; }
    setUser(u);
    setLoadError("");
  }), [admin, router]);
  const blocked = !!(admin && user?.role === "teacher" && !teacherMayOpen(pathname));
  useEffect(() => { if (blocked) router.replace("/admin"); }, [blocked, router]);
  // 401 goes to the sign-in page by itself (lib/api.ts); anything else is shown, and tried again when back online.
  const firstLoad = useCallback(() => load().catch((e) => { if ((e as ApiError).status !== 401) setLoadError((e as Error).message); }), [load]);
  useEffect(() => { firstLoad(); }, [firstLoad]);
  useEffect(() => {
    if (!loadError) return;
    window.addEventListener("online", firstLoad);
    return () => window.removeEventListener("online", firstLoad);
  }, [loadError, firstLoad]);

  if (!user && loadError) {
    return (
      <Card className="mx-auto mt-16 max-w-md p-8 text-center">
        <h1 className="text-lg font-semibold">This page could not load</h1>
        <p role="alert" className="mt-2 text-sm text-slate-600">{loadError}</p>
        <Button className="mt-6" onClick={() => { setLoadError(""); firstLoad(); }}>Try again</Button>
      </Card>
    );
  }
  if (!user || blocked) return <Spinner />;
  const nav: (NavItem | NavGroup)[] = admin ? ADMIN_NAV.filter((item) => user.role === "admin" || !item.adminOnly) : STUDENT_NAV;
  const isActive = (href: string) => pathname === href || (href !== "/admin" && pathname.startsWith(href + "/"));
  const toggleGroup = (label: string) => setFoldedGroups((s) => {
    const n = new Set(s);
    if (n.has(label)) n.delete(label); else n.add(label);
    return n;
  });
  const navLink = (item: NavItem, sub = false, small = false) => {
    const Icon = item.icon;
    return (
      <Link key={item.href} href={item.href} data-tour={`nav-${item.href}`} onClick={() => setOpen(false)} aria-current={isActive(item.href) ? "page" : undefined}
        title={small ? item.label : undefined} aria-label={small ? item.label : undefined}
        className={cx("flex items-center gap-3 rounded-lg py-2 text-sm transition-colors", small ? "justify-center px-0" : sub ? "pl-9 pr-3" : "px-3",
          isActive(item.href) ? "bg-brand-600 font-medium text-white" : "text-slate-300 hover:bg-white/5 hover:text-white")}>
        <Icon className="size-4 shrink-0" />
        {!small && <span className="flex-1">{item.label}</span>}
      </Link>
    );
  };

  const logout = async () => {
    try { await api("/auth/logout", { method: "POST" }); } catch (e) {
      // Only the server can end the session: say so, or someone on a shared computer walks away still signed in.
      window.alert(`You are still signed in. ${(e as Error).message}`);
      return;
    }
    router.replace("/login");
  };

  // Students on the free tier (no paid plan) see Upgrade buttons, which open the plans page.
  const needsUpgrade = !!user && user.role === "student" && !user.has_active_plan;

  const renderSidebar = (small: boolean, desktop: boolean) => (
    <nav className={cx("flex h-full flex-col bg-sidebar py-5", small ? "px-2" : "px-3")}>
      <div className={cx("flex items-center gap-2 pb-6", small ? "flex-col px-0" : "px-2")}>
        {!small && <Link href="/" className="min-w-0 flex-1"><Logo light /></Link>}
        {desktop && (
          <button onClick={toggleRail} title={small ? "Expand menu" : "Collapse menu"} aria-label={small ? "Expand menu" : "Collapse menu"}
            aria-expanded={!small} className="rounded-lg p-1.5 text-slate-400 hover:bg-white/5 hover:text-white">
            {small ? <PanelLeftOpen className="size-4" /> : <PanelLeftClose className="size-4" />}
          </button>
        )}
      </div>
      <div className="flex-1 space-y-0.5">
        {nav.map((item) => {
          if ("href" in item) return navLink(item, false, small);
          if (small) {  // rail: the group's pages as icons, without the group heading or "Soon" items
            return (
              <div key={item.label} className="space-y-0.5 border-t border-white/10 pt-1.5 mt-1.5">
                {item.items.map((sub) => ("href" in sub ? navLink(sub, true, true) : null))}
              </div>
            );
          }
          const GroupIcon = item.icon;
          const folded = foldedGroups.has(item.label);
          return (
            <div key={item.label} className="pt-1">
              <button onClick={() => toggleGroup(item.label)} aria-expanded={!folded}
                className="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-sm font-semibold text-white hover:bg-white/5">
                <GroupIcon className="size-4 shrink-0" />
                <span className="flex-1">{item.label}</span>
                <ChevronDown className={cx("size-4 shrink-0 text-slate-400 transition-transform", folded && "-rotate-90")} />
              </button>
              {!folded && <div className="mt-0.5 space-y-0.5">
                {item.items.map((sub) => {
                  if ("href" in sub) return navLink(sub, true);
                  const SubIcon = sub.icon;
                  return (
                    <div key={sub.label} className="flex items-center gap-3 rounded-lg px-3 py-2 pl-9 text-sm text-slate-500">
                      <SubIcon className="size-4 shrink-0" />
                      <span className="flex-1">{sub.label}</span>
                      <span className="rounded-full border border-white/20 px-1.5 py-0.5 text-[10px] leading-none text-slate-400">Soon</span>
                    </div>
                  );
                })}
              </div>}
            </div>
          );
        })}
      </div>
      <div className="space-y-0.5 border-t border-white/10 pt-3">
        {needsUpgrade && (
          <Link href="/pricing" data-tour="nav-upgrade" onClick={() => setOpen(false)} title={small ? "Upgrade" : undefined} aria-label={small ? "Upgrade" : undefined}
            className={cx("mb-2 flex items-center gap-2 rounded-full bg-brand-600 py-2 text-sm font-semibold text-white hover:bg-brand-700",
              small ? "justify-center" : "justify-center px-3")}>
            <Sparkles className="size-4 shrink-0" />{!small && " Upgrade"}
          </Link>
        )}
        <Link href="/account" data-tour="nav-account" onClick={() => setOpen(false)} title={small ? "Account and Billing" : undefined} aria-label={small ? "Account and Billing" : undefined}
          className={cx("flex items-center gap-3 rounded-lg py-2 text-sm transition-colors", small ? "justify-center" : "px-3",
            isActive("/account") ? "bg-brand-600 font-medium text-white" : "text-slate-300 hover:bg-white/5 hover:text-white")}>
          <Settings className="size-4 shrink-0" />{!small && " Account and Billing"}
        </Link>
        <button onClick={logout} title={small ? "Sign Out" : undefined} aria-label={small ? "Sign Out" : undefined}
          className={cx("flex w-full items-center gap-3 rounded-lg py-2 text-left text-sm text-slate-300 hover:bg-white/5 hover:text-white", small ? "justify-center" : "px-3")}>
          <LogOut className="size-4 shrink-0" />{!small && " Sign Out"}
        </button>
      </div>
    </nav>
  );

  return (
    <UserCtx.Provider value={{ user, refresh: load }}>
    <HeaderSlotCtx.Provider value={setHeaderSlot}>
      <JobTicker />
      <div className="app-ui flex min-h-screen">
        <aside className={cx("fixed inset-y-0 left-0 z-20 hidden transition-[width] duration-200 lg:block", rail ? "w-16" : "w-60")}>{renderSidebar(rail, true)}</aside>
        {open && (
          <div className="fixed inset-0 z-40 lg:hidden">
            <div className="absolute inset-0 bg-slate-900/50" onClick={() => setOpen(false)} />
            <aside className="absolute inset-y-0 left-0 w-64">{renderSidebar(false, false)}</aside>
          </div>
        )}
        <div className={cx("min-w-0 flex-1 transition-[padding] duration-200", rail ? "lg:pl-16" : "lg:pl-60")}>
          {/* Top bar: menu on phones; for admins, the switch between the admin area and the student view (top right). */}
          <header className={cx("sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-slate-200 bg-white/90 px-4 backdrop-blur sm:px-8",
            !isStaff(user) && !headerSlot && "lg:hidden")}>
            <button onClick={() => setOpen(!open)} aria-label="Menu" className="rounded p-1.5 hover:bg-slate-100 lg:hidden">
              {open ? <X className="size-5" /> : <Menu className="size-5" />}
            </button>
            <div className="lg:hidden"><Logo /></div>
            {headerSlot && <div className="hidden min-w-0 flex-1 lg:block">{headerSlot}</div>}
            {needsUpgrade && (
              <Link href="/pricing" className="ml-auto inline-flex h-9 items-center gap-1.5 rounded-full bg-brand-600 px-3 text-sm font-semibold text-white hover:bg-brand-700 lg:hidden">
                <Sparkles className="size-4" /> Upgrade</Link>
            )}
            {isStaff(user) && (
              <Link href={admin ? "/dashboard" : "/admin"}
                className="ml-auto inline-flex h-9 items-center gap-2 rounded-lg bg-white px-3 text-sm font-medium text-ink shadow-sm ring-1 ring-slate-200 hover:bg-slate-50">
                {admin ? <><Eye className="size-4" /> Student view</> : <><Shield className="size-4" /> {user.role === "admin" ? "Admin" : "Teacher"}</>}
              </Link>
            )}
          </header>
          {/* On phones and tablets the top bar has no room beside the logo, so the page's top-bar content gets its own row. */}
          {headerSlot && <div className="px-4 pt-4 sm:px-8 lg:hidden">{headerSlot}</div>}
          <main className="mx-auto max-w-[1500px] px-4 py-8 sm:px-8">{children}</main>
        </div>
      </div>
    </HeaderSlotCtx.Provider>
    </UserCtx.Provider>
  );
}
