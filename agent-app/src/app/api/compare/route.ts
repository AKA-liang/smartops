import { NextRequest } from "next/server";
import { prisma } from "@/lib/prisma";

const LANGGRAPH_URL = process.env.LANGGRAPH_URL || "http://localhost:8000";

export async function POST(req: NextRequest) {
  const body = await req.json();
  const userId = req.headers.get("x-user-id") || "";
  const userRole = req.headers.get("x-user-role") || "purchaser";
  const productIds: string[] = (body.product_ids || []).map((id: unknown) => String(id).trim()).filter(Boolean);

  const resp = await fetch(`${LANGGRAPH_URL}/compare`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "x-user-id": userId,
      "x-user-role": userRole,
    },
    body: JSON.stringify({ product_ids: productIds }),
  });

  const responseText = await resp.text();

  if (!resp.ok) {
    return new Response(JSON.stringify({ error: responseText }), { status: resp.status, headers: { "Content-Type": "application/json" } });
  }

  if (userId && userId !== "anonymous") {
    try {
      const result = JSON.parse(responseText);
      const products = result.products || [];
      const productNames = products.map((p: any) => p.product_name || "").filter(Boolean);
      const firstProductName = productNames[0] || "";

      await prisma.generationHistory.create({
        data: {
          userId: BigInt(userId),
          module: "compare",
          productId: products[0]?.source_row_id || null,
          platformProductId: productIds[0] || null,
          productName: (productNames.length > 1 ? productNames.join(" / ") : firstProductName).slice(0, 200),
          params: { productIds },
          content: JSON.stringify({ type: "compare", products, generatedAt: new Date().toISOString() }),
        },
      });
    } catch { /* save failure does not block the response */ }
  }

  return new Response(responseText, { headers: { "Content-Type": "application/json" } });
}
