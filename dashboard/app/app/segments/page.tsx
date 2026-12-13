"use client";

import { useRouter } from "next/navigation";
import { useApp } from "../../../components/AppShell";
import { Segments } from "../../../components/Segments";

export default function Page() {
  const router = useRouter(); const { reload } = useApp();
  return <Segments onGenerated={() => { reload(); router.push("/app/review/"); }} />;
}
