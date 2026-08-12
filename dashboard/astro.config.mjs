import { defineConfig } from "astro/config";

// Static build. The output in dist/ is served by the FastAPI container at
// /admin/dashboard, so the whole product still ships in one `docker compose up`.
// The app is a client-rendered admin surface: every data call goes to the
// same-origin JSON API with a bearer token from localStorage, so no server
// runtime is needed here and there is no CORS to configure.
export default defineConfig({
  output: "static",
  base: "/admin/dashboard",
  build: {
    assets: "_assets",
  },
  devToolbar: { enabled: false },
});
