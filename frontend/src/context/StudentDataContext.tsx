import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  ReactNode,
} from "react";
import { useLocation } from "react-router-dom";
import { getProfile, getProgress, isLoggedIn, Student, Progress } from "../utils/api";

interface StudentDataContextValue {
  student: Student | null;
  progress: Progress | null;
  loading: boolean;
  error: string | null;
  refresh: () => Promise<void>;
}

const StudentDataContext = createContext<StudentDataContextValue | null>(null);

/**
 * Single shared fetch of profile+progress, cached for the lifetime of the app shell
 * so Dashboard and Progress pages don't each independently refetch on every mount.
 * Re-checked on route change (rather than only on mount) since login/logout happen
 * via client-side navigation without remounting this provider.
 */
export function StudentDataProvider({ children }: { children: ReactNode }) {
  const location = useLocation();
  const [student, setStudent] = useState<Student | null>(null);
  const [progress, setProgress] = useState<Progress | null>(null);
  const [loading, setLoading] = useState(isLoggedIn());
  const [error, setError] = useState<string | null>(null);
  const fetchedOnce = useRef(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [s, p] = await Promise.all([getProfile(), getProgress()]);
      setStudent(s);
      setProgress(p);
      fetchedOnce.current = true;
    } catch (err: any) {
      if (err?.response?.status === 404 || err?.response?.status === 401) {
        localStorage.clear();
        window.location.href = "/login";
        return;
      }
      setError(
        "We couldn't reach the Guru's study right now. Check your connection and try again."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  const refresh = useCallback(async () => {
    await load();
  }, [load]);

  useEffect(() => {
    if (!isLoggedIn()) {
      if (fetchedOnce.current) {
        fetchedOnce.current = false;
        setStudent(null);
        setProgress(null);
      }
      return;
    }
    if (fetchedOnce.current) return;
    fetchedOnce.current = true;
    load();
  }, [location.pathname, load]);

  const value = useMemo(
    () => ({ student, progress, loading, error, refresh }),
    [student, progress, loading, error, refresh]
  );

  return <StudentDataContext.Provider value={value}>{children}</StudentDataContext.Provider>;
}

export function useStudentData() {
  const ctx = useContext(StudentDataContext);
  if (!ctx) throw new Error("useStudentData must be used within StudentDataProvider");
  return ctx;
}
