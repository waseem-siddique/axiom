import { useEffect } from "react";
import { animate, motion, useMotionValue, useTransform } from "motion/react";
import { EASE_GLIDE } from "../lib/motion.js";

/**
 * A tasteful rise-and-fade. Use `delay` for a hand-set offset, or set `inView`
 * to only trigger when scrolled into view (one-shot). Respects reduced motion
 * because the global CSS zeroes motion durations.
 */
export function Reveal({
  children,
  delay = 0,
  y = 12,
  inView = false,
  className,
  ...rest
}) {
  const props = inView
    ? {
        initial: { opacity: 0, y },
        whileInView: { opacity: 1, y: 0 },
        viewport: { once: true, margin: "-60px" },
      }
    : {
        initial: { opacity: 0, y },
        animate: { opacity: 1, y: 0 },
      };
  return (
    <motion.div
      className={className}
      transition={{ duration: 0.4, delay, ease: EASE_GLIDE }}
      {...props}
      {...rest}
    >
      {children}
    </motion.div>
  );
}

/**
 * Counts a number up from zero the first time it mounts. Keeps a stable tabular
 * width via the parent's `stat-value` font so the layout never jiggles. Pass
 * `suffix`/`prefix` and `decimals` to shape the final string.
 */
export function CountUp({ to, suffix = "", prefix = "", decimals = 0, duration = 0.9, delay = 0 }) {
  const value = useMotionValue(0);
  const text = useTransform(value, (v) => `${prefix}${v.toFixed(decimals)}${suffix}`);
  useEffect(() => {
    const controls = animate(value, to, { duration, delay, ease: EASE_GLIDE });
    return () => controls.stop();
  }, [to, duration, delay]);
  return <motion.span className="num">{text}</motion.span>;
}
