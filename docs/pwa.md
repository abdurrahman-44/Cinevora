# Install Cinevora

Open Cinevora over HTTPS in production or on localhost for development. Use the browser's install menu, or select **Install Cinevora** when the browser offers it. On iPhone or iPad, use Safari's Share menu and choose **Add to Home Screen**. The app supplies a standalone manifest, launcher icons and branded startup colors. [Browser installation behavior](https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Guides/Installing)

The service worker activates in the production build and caches the offline screen and its branding assets. If a navigation loses network access, it shows a retry link. The catalog, API, captions, account data, and videos require a connection. Offline film downloads are unavailable.

On small screens, the bottom navigation links to Home, Search, My List, Parties, and Account. Cinevora uses the display safe area so these links stay accessible near the bottom of the screen.

To regenerate the icons from the original SVG, run `node scripts/render-pwa-icons.mjs` from `frontend` after installing Playwright Chromium, or with Microsoft Edge on Windows.

The production browser check uses a fresh persistent Chromium profile to verify installability criteria. It checks the icon dimensions, mobile navigation, a simulated loss of connection, return online, and the exact shell cache contents. Native installation on iOS and Android has not been tested here.
