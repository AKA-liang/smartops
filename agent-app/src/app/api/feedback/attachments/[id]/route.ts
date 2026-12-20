import { NextRequest, NextResponse } from "next/server";
import { prisma } from "@/lib/prisma";
import { readFeedbackFile } from "@/lib/feedback-attachments";

export async function GET(req: NextRequest, { params }: { params: { id: string } }) {
  const userId = req.headers.get("x-user-id");
  const role = req.headers.get("x-user-role") || "purchaser";
  if (!userId) return NextResponse.json({ error: "Unauthorized" }, { status: 401 });

  const rows = await prisma.$queryRaw<Array<{
    id: bigint;
    userId: bigint;
    mimeType: string;
    originalName: string;
    storagePath: string;
  }>>`
    SELECT a.id, f.userId, a.mimeType, a.originalName, a.storagePath
    FROM FeedbackAttachment a
    JOIN Feedback f ON f.id = a.feedbackId
    WHERE a.id = ${BigInt(params.id)}
    LIMIT 1
  `;

  const attachment = rows[0];
  if (!attachment) return NextResponse.json({ error: "Attachment not found" }, { status: 404 });
  if (role === "purchaser" && String(attachment.userId) !== userId) {
    return NextResponse.json({ error: "Forbidden" }, { status: 403 });
  }

  try {
    const file = await readFeedbackFile(attachment.storagePath);
    return new NextResponse(file, {
      headers: {
        "Content-Type": attachment.mimeType,
        "Content-Disposition": `inline; filename="${encodeURIComponent(attachment.originalName)}"`,
        "Cache-Control": "private, max-age=900",
      },
    });
  } catch {
    return NextResponse.json({ error: "Attachment file missing" }, { status: 404 });
  }
}
