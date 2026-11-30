import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import { api } from '@/api/client';
import { detectTheme, initTelegram, webApp } from '@/telegram';
import { applyPreferences, DEFAULT_PREFS } from '@/personalization';
import type { OnboardingStatus, PersonalizationPreferences, Theme, UserProfile } from '@/types';

interface AppContextValue {
  user: UserProfile | null;
  loading: boolean;
  error: string | null;
  theme: Theme;
  setTheme: (t: Theme) => void;
  preferences: PersonalizationPreferences;
  setPreferences: (p: PersonalizationPreferences) => void;
  savePreferences: (patch: Partial<PersonalizationPreferences>) => Promise<void>;
  onboarding: OnboardingStatus | null;
  finishOnboarding: () => Promise<void>;
  reloadUser: () => Promise<void>;
  toast: string | null;
  showToast: (message: string) => void;
}

const AppContext = createContext<AppContextValue | null>(null);

export function AppProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [theme, setThemeState] = useState<Theme>(() => {
    const stored = localStorage.getItem('chronomate_theme') as Theme | null;
    return stored ?? detectTheme();
  });
  const [toast, setToast] = useState<string | null>(null);
  const [preferences, setPreferencesState] = useState<PersonalizationPreferences>(DEFAULT_PREFS);
  const [onboarding, setOnboarding] = useState<OnboardingStatus | null>(null);

  const showToast = useCallback((message: string) => {
    setToast(message);
    window.setTimeout(() => setToast(null), 3200);
  }, []);

  const setTheme = useCallback((t: Theme) => {
    setThemeState(t);
    localStorage.setItem('chronomate_theme', t);
  }, []);

  const setPreferences = useCallback((p: PersonalizationPreferences) => {
    setPreferencesState(p);
  }, []);

  const savePreferences = useCallback(async (patch: Partial<PersonalizationPreferences>) => {
    const updated = await api.updatePreferences(patch);
    setPreferencesState(updated);
    applyPreferences(updated, webApp()?.themeParams ?? {});
  }, []);

  const finishOnboarding = useCallback(async () => {
    setOnboarding(await api.getOnboardingStatus());
  }, []);

  const reloadUser = useCallback(async () => {
    try {
      setUser(await api.me());
    } catch {
      /* ignore */
    }
  }, []);

  useEffect(() => {
    initTelegram();
    applyPreferences(preferences, webApp()?.themeParams ?? {});
  }, [preferences]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        await api.authenticate();
        const [profile, prefs, onboard] = await Promise.all([
          api.me(),
          api.getPreferences(),
          api.getOnboardingStatus(),
        ]);
        if (!cancelled) {
          setUser(profile);
          setPreferencesState(prefs);
          setOnboarding(onboard);
        }
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Authentication failed');
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <AppContext.Provider value={{
      user, loading, error, theme, setTheme,
      preferences, setPreferences, savePreferences,
      onboarding, finishOnboarding,
      reloadUser, toast, showToast,
    }}>
      {children}
    </AppContext.Provider>
  );
}

export function useApp(): AppContextValue {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error('useApp must be used within AppProvider');
  return ctx;
}
