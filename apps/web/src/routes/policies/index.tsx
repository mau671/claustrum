import { createFileRoute } from "@tanstack/react-router";

import { buildSeoMeta } from "@/lib/seo";

export const Route = createFileRoute("/policies/")({
  head: () =>
    buildSeoMeta({
      title: "Reglamento y políticas | Claustrum",
      description: "Reglamento, políticas de uso, privacidad, moderación y contacto de Claustrum.",
      breadcrumbName: "Políticas",
      urlPath: "/policies",
      dateModified: "2026-12-13",
      authorName: "Mauricio González Prendas",
    }),
});
