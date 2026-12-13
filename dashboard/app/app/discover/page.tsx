"use client";

import { useRouter } from "next/navigation";
import { useApp } from "../../../components/AppShell";
import { Discover } from "../../../components/Discover";

export default function Page() {
  const router = useRouter(); const { reload } = useApp();
  return <Discover onSelected={() => router.push("/app/videos/")} onNeedKey={reload} />;
}
