import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { hydroApi, setApiBaseUrl } from "@/services/api";
import type { AppSettings, HealthResponse } from "@/types/api";

const STORAGE_KEY = "hydrovision_settings_v2";

const DEFAULT_SETTINGS: AppSettings = {
  theme: "dark",
  googleMapsApiKey: import.meta.env.VITE_GOOGLE_MAPS_API_KEY || "",
  defaultMapView: "river",
  apiBaseUrl: import.meta.env.VITE_API_BASE_URL || "",
};

interface AppContextValue {
  settings: AppSettings;
  updateSettings: (patch: Partial<AppSettings>) => void;
  toggleTheme: () => void;
  health: HealthResponse | null;
  healthError: string | null;
  refreshHealth: () => Promise<void>;
  effectiveGoogleMapsKey: string;
}

const AppContext = createContext<AppContextValue | null>(null);

function loadInitialSettings(): AppSettings {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return DEFAULT_SETTINGS;
    return { ...DEFAULT_SETTINGS, ...JSON.parse(raw) };
  } catch {
    return DEFAULT_SETTINGS;
  }
}

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [settings, setSettings] = useState<AppSettings>(loadInitialSettings);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);

  useEffect(() => {
    const root = document.documentElement;
    if (settings.theme === "dark") {
      root.classList.add("dark");
    } else {
      root.classList.remove("dark");
    }
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(settings));
    } catch {
      // ignore storage quota errors
    }
  }, [settings]);

  useEffect(() => {
    setApiBaseUrl(settings.apiBaseUrl);
  }, [settings.apiBaseUrl]);

  const refreshHealth = useCallback(async () => {
    try {
      const res = await hydroApi.getHealth();
      setHealth(res);
      setHealthError(null);
    } catch (err: any) {
      setHealthError(err?.message || "Cannot connect to HydroVision API backend");
    }
  }, []);

  useEffect(() => {
    refreshHealth();
    const timer = window.setInterval(refreshHealth, 45000);
    return () => window.clearInterval(timer);
  }, [refreshHealth]);

  const updateSettings = useCallback((patch: Partial<AppSettings>) => {
    setSettings((prev) => ({ ...prev, ...patch }));
  }, []);

  const toggleTheme = useCallback(() => {
    setSettings((prev) => ({ ...prev, theme: prev.theme === "dark" ? "light" : "dark" }));
  }, []);

  const effectiveGoogleMapsKey = (
    settings.googleMapsApiKey ||
    import.meta.env.VITE_GOOGLE_MAPS_API_KEY ||
    ""
  ).trim();

  return (
    <AppContext.Provider
      value={{
        settings,
        updateSettings,
        toggleTheme,
        health,
        healthError,
        refreshHealth,
        effectiveGoogleMapsKey,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useAppContext() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useAppContext must be used inside AppProvider");
  return ctx;
}
