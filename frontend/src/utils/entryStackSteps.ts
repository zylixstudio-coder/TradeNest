/** Temporarily hidden — mirrors commented gates in backend entry_stack.py */
export const DISABLED_ENTRY_STACK_KEYS = new Set([
  "bos_and_break_distance",
  "barrier_distance",
]);

export function visibleEntryStackSteps<T extends { key?: string }>(steps: T[] | null | undefined): T[] {
  return (steps ?? []).filter((s) => !s.key || !DISABLED_ENTRY_STACK_KEYS.has(s.key));
}
