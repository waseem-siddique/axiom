// Small hooks that keep the interface stable while the screen changes shape:
// a fold, an unfold, a rotation or a browser resize.
import { useEffect, useRef, useState } from "react";

export function usePersistentState(key, initial) {
  const [value, setValue] = useState(() => {
    try {
      const raw = window.localStorage.getItem(key);
      if (raw !== null) return JSON.parse(raw);
    } catch {
      /* storage can be blocked; fall back to the default */
    }
    return typeof initial === "function" ? initial() : initial;
  });

  useEffect(() => {
    try {
      window.localStorage.setItem(key, JSON.stringify(value));
    } catch {
      /* ignore quota or privacy-mode errors */
    }
  }, [key, value]);

  return [value, setValue];
}

function readViewport() {
  const width = window.visualViewport?.width ?? window.innerWidth;
  const height = window.visualViewport?.height ?? window.innerHeight;
  return {
    width: Math.round(width),
    height: Math.round(height),
    tiny: width < 420,
    compact: width < 768,
    wide: width >= 1280,
    landscape: width > height,
  };
}

export function useViewport() {
  const [viewport, setViewport] = useState(readViewport);

  useEffect(() => {
    let frame = 0;
    const update = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => setViewport(readViewport()));
    };
    window.addEventListener("resize", update);
    window.addEventListener("orientationchange", update);
    window.visualViewport?.addEventListener("resize", update);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("resize", update);
      window.removeEventListener("orientationchange", update);
      window.visualViewport?.removeEventListener("resize", update);
    };
  }, []);

  return viewport;
}

// Remembers where the page was scrolled to, per route, so a rotation or a
// fold does not throw the reader back to the top.
export function useScrollRestore(key) {
  useEffect(() => {
    const storageKey = `axiom:scroll:${key}`;
    const saved = Number(window.sessionStorage.getItem(storageKey) || 0);
    if (saved > 0) window.scrollTo({ top: saved });
    let frame = 0;
    const onScroll = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        try {
          window.sessionStorage.setItem(storageKey, String(window.scrollY));
        } catch {
          /* ignore */
        }
      });
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("scroll", onScroll);
    };
  }, [key]);
}

export function useEscape(handler, active = true) {
  const ref = useRef(handler);
  ref.current = handler;
  useEffect(() => {
    if (!active) return undefined;
    const onKey = (event) => {
      if (event.key === "Escape") ref.current();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [active]);
}

/** Update CSS spotlight coordinates on interactive cards without React re-renders. */
export function onSpotlightMove(event) {
  const el = event.currentTarget;
  const rect = el.getBoundingClientRect();
  el.style.setProperty("--spot-x", `${Math.round(event.clientX - rect.left)}px`);
  el.style.setProperty("--spot-y", `${Math.round(event.clientY - rect.top)}px`);
}
