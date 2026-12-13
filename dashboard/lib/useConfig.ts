"use client";

import { useCallback, useEffect, useState } from "react";
import { Config, api } from "./api";

/** Loads /config and reloads it on logout. */
export function useConfig() {
  const [config, setConfig] = useState<Config | null>(null);
  const [offline, setOffline] = useState(false);
  const load = useCallback(async () => {
    try { setConfig(await api<Config>("/config")); setOffline(false); } catch { setOffline(true); }
  }, []);
  useEffect(() => {
    load();
    window.addEventListener("clipd:logout", load);
    return () => window.removeEventListener("clipd:logout", load);
  }, [load]);
  return { config, offline, reload: load };
}
