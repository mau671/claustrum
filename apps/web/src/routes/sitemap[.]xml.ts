import { createFileRoute } from "@tanstack/react-router";

import { apiClient } from "@/lib/api/client";
import { filterUiUniversities } from "@/lib/university-context";

export const Route = createFileRoute("/sitemap.xml")({
  server: {
    handlers: {
      GET: async () => {
        let universities: Array<{ id: number; slug?: string; short_name?: string }> = [];
        try {
          const data = await apiClient<Array<{ id: number; slug?: string; short_name?: string }>>(
            "/universities",
          );
          universities = filterUiUniversities(data ?? []);
        } catch {
          universities = [];
        }

        let allProfessors: { id: string | number }[] = [];
        const limit = 200;
        const seenProfessorIds = new Set<string | number>();
        for (const university of universities) {
          let offset = 0;
          while (true) {
            try {
              const data = await apiClient<Array<{ id: number }>>(
                `/professors?universityId=${university.id}&limit=${limit}&offset=${offset}&onlyWithApprovedReviews=true`,
              );

              if (!data || data.length === 0) {
                break;
              }

              for (const professor of data) {
                if (!seenProfessorIds.has(professor.id)) {
                  seenProfessorIds.add(professor.id);
                  allProfessors.push(professor);
                }
              }

              if (data.length < limit) {
                break;
              }

              offset += limit;
            } catch {
              break;
            }
          }
        }

        const baseUrl = "https://claustrum.maugp.com";

        const urls: Array<{ loc: string; priority: number; changefreq: string }> = [
          { loc: `${baseUrl}/schedule`, priority: 1.0, changefreq: "weekly" },
          { loc: `${baseUrl}/curriculum`, priority: 0.9, changefreq: "weekly" },
          { loc: `${baseUrl}/professors`, priority: 0.9, changefreq: "weekly" },
          { loc: `${baseUrl}/evaluations`, priority: 0.9, changefreq: "weekly" },
          { loc: `${baseUrl}/policies`, priority: 0.6, changefreq: "monthly" },
        ];

        for (const university of universities) {
          urls.push(
            { loc: `${baseUrl}/schedule?u=${university.id}`, priority: 0.9, changefreq: "weekly" },
            {
              loc: `${baseUrl}/curriculum?u=${university.id}`,
              priority: 0.8,
              changefreq: "weekly",
            },
            {
              loc: `${baseUrl}/professors?u=${university.id}`,
              priority: 0.8,
              changefreq: "weekly",
            },
            {
              loc: `${baseUrl}/evaluations?u=${university.id}`,
              priority: 0.8,
              changefreq: "weekly",
            },
          );
        }

        if (allProfessors.length > 0) {
          for (const professor of allProfessors) {
            urls.push({
              loc: `${baseUrl}/professors/${professor.id}`,
              priority: 0.8,
              changefreq: "weekly",
            });
          }
        }

        const xml = `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${urls
  .map(
    (url) => `  <url>
    <loc>${url.loc}</loc>
    <changefreq>${url.changefreq}</changefreq>
    <priority>${url.priority}</priority>
  </url>`,
  )
  .join("\n")}
</urlset>`;

        return new Response(xml, {
          headers: {
            "Content-Type": "application/xml",
            "Cache-Control": "public, max-age=86400, s-maxage=86400",
          },
        });
      },
    },
  },
});
