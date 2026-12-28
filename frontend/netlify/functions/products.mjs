import { compareWeb, findAnchor } from "../../server/productWeb.mjs";

export const config={rateLimit:{windowLimit:10,windowSize:60,aggregateBy:["ip","domain"]}};

export default async function products(request) {
  const error=(reason,status)=>Response.json({reason},{status,headers:{"Cache-Control":"no-store"}});
  if (request.method!=="GET") return error("method",405);
  const params=new URL(request.url).searchParams;
  const anchor=findAnchor(params.get("ticker"),params.get("product"));
  if (!anchor || params.size!==2) return error("unknown product",400);
  try {
    const signal=AbortSignal.any([request.signal,AbortSignal.timeout(23500)]);
    const result=await compareWeb(anchor,signal);
    const complete=result.matches.length>0 && result.search.status==="complete" &&
      !result.attempts.some(a=>a.state==="unavailable");
    return Response.json(result,{headers:{
      "Cache-Control":"public, max-age=60",
      "Netlify-CDN-Cache-Control":"public, durable, s-maxage="+(complete ? 3600:300),
    }});
  } catch (err) {
    return err.message==="issuer" ? error("listing changed",404) : error("unavailable",503);
  }
}
