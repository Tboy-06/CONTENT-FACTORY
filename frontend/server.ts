import express from "express";
import path from "path";
import { createServer as createViteServer } from "vite";
import dotenv from "dotenv";

dotenv.config();

const PORT = Number(process.env.PORT || process.env.FRONTEND_PORT || 3000);
// Local-only by default: the studio has no login, so binding to 0.0.0.0 would let
// anyone on the same Wi-Fi change settings and API keys. Set FRONTEND_BIND_HOST=0.0.0.0
// only if you deliberately want LAN access.
const HOST = process.env.FRONTEND_BIND_HOST || "127.0.0.1";
const BACKEND_PORT = process.env.BACKEND_PORT || "8000";

async function startServer() {
  const app = express();

  // Vite middleware setup (this handles the proxying for /api to FastAPI on 8000)
  if (process.env.NODE_ENV !== "production") {
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: "spa"
    });
    app.use(vite.middlewares);
  } else {
    const distPath = path.join(process.cwd(), "dist");
    app.use(express.static(distPath));
    app.get("*", (req, res) => {
      res.sendFile(path.join(distPath, "index.html"));
    });
  }

  app.listen(PORT, HOST, () => {
    console.log(`CONTENT-FACTORY Server running on http://${HOST}:${PORT}`);
    console.log(`Vite is proxying /api requests to FastAPI backend on port ${BACKEND_PORT}.`);
  });
}

startServer();
