import { discover } from "../../server/edgar.mjs";

export const config = {
  rateLimit:{windowLimit:30,windowSize:60,aggregateBy:["ip","domain"]},
};

export default async function handler(request) {
  const params=new URL(request.url).searchParams;
  const ticker=params.get("ticker"),topic=params.get("topic") || "";
  const error=(reason,status)=>Response.json({reason},{status,headers:{"Cache-Control":"no-store"}});
  if (request.method!=="GET") return error("method",405);
  if (!ticker || !/^[A-Z0-9][A-Z0-9.-]{0,14}$/.test(ticker) ||
    (topic && (!/^[a-z0-9][a-z0-9 -]{3,54}$/.test(topic) || topic.trim()!==topic))) return error("query",400);
  if (!process.env.SEC_USER_AGENT?.includes("@")) return error("configuration",503);
  try {
    const signal=AbortSignal.any([request.signal,AbortSignal.timeout(14500)]);
    const data=await discover(ticker,topic,signal);
    return Response.json(data,{headers:{"Cache-Control":"public, max-age=600",
      "Netlify-CDN-Cache-Control":"public, durable, s-maxage=3600"}});
  } catch (e) {
    if (["unlisted","missing","unsupported"].includes(e.message)) return error(e.message,404);
    return e.message==="limited" ? error("limited",429) : error("upstream",503);
  }
}
