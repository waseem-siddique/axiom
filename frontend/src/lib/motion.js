/** Shared spring and easing constants for smooth, consistent micro-interactions. */

export const SPRING_SNAPPY = {
  type: "spring",
  stiffness: 460,
  damping: 34,
  mass: 0.78,
};

export const SPRING_PANEL = {
  type: "spring",
  stiffness: 360,
  damping: 34,
  mass: 0.9,
};

export const EASE_GLIDE = [0.22, 1, 0.36, 1];
