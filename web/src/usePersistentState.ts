import { useCallback, useRef, useState, type Dispatch, type SetStateAction } from "react";

/**
 * Keeps small UI preferences (filters, selected report, sort order) while a page
 * unmounts during navigation and when the browser reloads.
 */
export function usePersistentState<T>(
  key: string,
  initialValue: T | (() => T),
): [T, Dispatch<SetStateAction<T>>] {
  const [value, setValue] = useState<T>(() => {
    try {
      const stored = window.localStorage.getItem(key);
      if (stored !== null) return JSON.parse(stored) as T;
    } catch {
      // Fall back to the supplied default when storage is unavailable or invalid.
    }
    return typeof initialValue === "function"
      ? (initialValue as () => T)()
      : initialValue;
  });

  const valueRef = useRef(value);

  const setPersistentValue = useCallback<Dispatch<SetStateAction<T>>>((nextValue) => {
    const next = typeof nextValue === "function"
      ? (nextValue as (previous: T) => T)(valueRef.current)
      : nextValue;
    valueRef.current = next;
    try {
      window.localStorage.setItem(key, JSON.stringify(next));
    } catch {
      // The page remains fully usable if the browser blocks storage.
    }
    setValue(next);
  }, [key]);

  return [value, setPersistentValue];
}
