"use client";

import { useRouter } from "next/navigation";
import { Sources } from "../../../components/Sources";

export default function Page() {
  const router = useRouter();
  return <Sources onAnalyzed={() => router.push("/app/segments/")} />;
}
