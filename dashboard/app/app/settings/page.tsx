"use client";

import { useApp } from "../../../components/AppShell";
import { Settings } from "../../../components/Settings";

export default function Page() { const { config, reload } = useApp(); return <Settings config={config} reloadConfig={reload} />; }
