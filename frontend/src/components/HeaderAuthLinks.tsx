"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { api, isStaff, type User } from "@/lib/api";
import { cx } from "./cx";

const linkClass = "whitespace-nowrap px-2 py-2 text-[13px] font-semibold uppercase tracking-wide text-brand-600 hover:text-brand-700";
const btnClass = "inline-flex h-9 items-center justify-center gap-2 whitespace-nowrap rounded-full bg-brand-600 px-4 text-sm font-semibold text-white transition-colors hover:bg-brand-700";

/** Login / Start free for visitors; a link back to the app for someone already signed in. */
export function HeaderAuthLinks() {
  // undefined = still checking, null = signed out
  const [user, setUser] = useState<User | null | undefined>(undefined);

  useEffect(() => {
    api<User>("/me", { noAuthRedirect: true }).then(setUser, () => setUser(null));
  }, []);

  if (user) {
    const href = isStaff(user) ? "/admin" : "/dashboard";
    return (
      <Link href={href} className={btnClass}>
        {isStaff(user) ? "Go to admin" : "My dashboard"}
      </Link>
    );
  }

  return (
    <div className={cx("flex items-center gap-3", user === undefined && "invisible")}>
      <Link href="/login" className={linkClass}>Login</Link>
      <Link href="/signup" className={btnClass}>Start free</Link>
    </div>
  );
}
