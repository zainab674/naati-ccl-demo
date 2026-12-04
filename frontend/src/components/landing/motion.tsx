"use client";

/**
 * Motion leaves for the landing page. Each one degrades to a static render under prefers-reduced-motion,
 * and continuous values (cursor position, scroll progress) live in motion values, never React state.
 */
import { motion, MotionConfig, useReducedMotion } from "motion/react";
import { type ReactNode, useSyncExternalStore } from "react";

export const EASE = [0.16, 1, 0.3, 1] as const;

const noop = () => () => {};

/**
 * Reduced-motion preference that is false until after hydration, so the server HTML and the first client render
 * always match. Movement is also switched off globally by MotionRoot (MotionConfig reducedMotion="user").
 */
export function useReduced() {
  const pref = useReducedMotion();
  const hydrated = useSyncExternalStore(noop, () => true, () => false);
  return hydrated && !!pref;
}

export function MotionRoot({ children }: { children: ReactNode }) {
  return <MotionConfig reducedMotion="user">{children}</MotionConfig>;
}

/** Fades and lifts its children in once, when scrolled into view (or on load, for the hero). */
export function Reveal({ children, className, delay = 0, y = 24, onLoad }: { children: ReactNode; className?: string; delay?: number; y?: number; onLoad?: boolean }) {
  const to = { opacity: 1, y: 0, filter: "blur(0px)" };
  return (
    <motion.div
      className={className}
      initial={{ opacity: 0, y, filter: "blur(6px)" }}
      {...(onLoad ? { animate: to } : { whileInView: to, viewport: { once: true, amount: 0.25 } })}
      transition={{ duration: 0.8, delay, ease: EASE }}
    >
      {children}
    </motion.div>
  );
}

/** Container whose direct StaggerItem children enter one after another. */
export function Stagger({ children, className, gap = 0.08, onLoad }: { children: ReactNode; className?: string; gap?: number; onLoad?: boolean }) {
  return (
    <motion.div
      className={className}
      initial="hidden"
      {...(onLoad ? { animate: "show" } : { whileInView: "show", viewport: { once: true, amount: 0.2 } })}
      variants={{ hidden: {}, show: { transition: { staggerChildren: gap } } }}
    >
      {children}
    </motion.div>
  );
}

export const itemVariants = {
  hidden: { opacity: 0, y: 22, filter: "blur(6px)" },
  show: { opacity: 1, y: 0, filter: "blur(0px)", transition: { duration: 0.75, ease: EASE } },
};

export function StaggerItem({ children, className }: { children: ReactNode; className?: string }) {
  return <motion.div className={className} variants={itemVariants}>{children}</motion.div>;
}
