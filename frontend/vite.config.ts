import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react(), {
    name: "sec-discovery",
    configureServer(server) {
      server.middlewares.use("/.netlify/functions/discover", async (req,res,next)=>{
        try {
          const {default:requestDiscovery}=await import("./netlify/functions/discover.mjs");
          const request=new Request("http://localhost"+req.url,{method:req.method});
          const response=await requestDiscovery(request);
          res.writeHead(response.status, Object.fromEntries(response.headers));
          res.end(await response.text());
        } catch (error) { next(error); }
      });
    },
  }],
  server: { port: 5173, host: "127.0.0.1", strictPort: true },
});
