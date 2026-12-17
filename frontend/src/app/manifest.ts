import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    id: "/",
    name: "Cinevora",
    short_name: "Cinevora",
    description: "Discover and watch independent films with verified playback.",
    start_url: "/",
    scope: "/",
    display: "standalone",
    background_color: "#08090F",
    theme_color: "#08090F",
    icons: [
      { src: "/pwa/icon-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
      { src: "/pwa/icon-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
      { src: "/pwa/maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
    shortcuts: [
      { name: "Search films", url: "/discover" },
      { name: "My List", url: "/my-list" },
      { name: "Watch parties", url: "/party" },
    ],
  };
}
