import { Suspense } from "react";
import { KnowledgeMap } from "@/components/knowledge/KnowledgeMap";
import { Loading } from "@/components/ui";

export default function MapPage() {
  return <Suspense fallback={<Loading />}><KnowledgeMap /></Suspense>;
}
