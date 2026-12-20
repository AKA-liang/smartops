import { NextRequest } from "next/server";
import { cachedJson } from "@/lib/bff-cache";

const LANGGRAPH_URL = process.env.LANGGRAPH_URL || "http://localhost:8000";

export async function GET(
  req: NextRequest,
  { params }: { params: { id: string } }
) {
  const userId = req.headers.get("x-user-id") || "anonymous";
  const userRole = req.headers.get("x-user-role") || "purchaser";
  return cachedJson(
    req,
    "products",
    async () => {
      const resp = await fetch(LANGGRAPH_URL + "/product/" + params.id, {
        method: "GET",
        headers: {
          "Content-Type": "application/json",
          "x-user-id": userId,
          "x-user-role": userRole,
        },
      });
      return { data: await resp.json(), status: resp.status };
    },
    { keyParts: [userRole] },
  );
}
