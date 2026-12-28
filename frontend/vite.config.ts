import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react(), {
    name: "sec-discovery",
    configureServer(server) {
      const functions={
        discover:()=>import("./netlify/functions/discover.mjs"),
        products:()=>import("./netlify/functions/products.mjs"),
      };
      for (const [name,load] of Object.entries(functions)) server.middlewares.use("/.netlify/functions/"+name, async (req,res,next)=>{
        try {
          const {default:requestDiscovery}=await load();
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
