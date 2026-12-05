import type { APIRoute } from "astro";

// Nothing here is for search engines: there is no public site.
export const GET: APIRoute = () => new Response("User-agent: *\nDisallow: /\n", { headers: { "content-type": "text/plain; charset=utf-8" } });
