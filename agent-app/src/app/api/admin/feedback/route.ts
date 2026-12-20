export const dynamic = "force-dynamic";

import { NextResponse } from "next/server";
import { Prisma } from "@prisma/client";
import { prisma } from "@/lib/prisma";
import { serializeAttachment } from "@/lib/feedback-attachments";

type Attachment = ReturnType<typeof serializeAttachment>;

export async function GET() {
  const feedbacks = await prisma.feedback.findMany({ orderBy: { createdAt: "desc" }, take: 200 });
  const attachmentMap = await loadAttachmentMap(feedbacks.map((f) => f.id));
  return NextResponse.json(feedbacks.map((f) => ({
    ...f,
    id: String(f.id),
    userId: String(f.userId),
    attachments: attachmentMap.get(String(f.id)) || [],
  })));
}

async function loadAttachmentMap(feedbackIds: bigint[]) {
  const result = new Map<string, Attachment[]>();
  if (feedbackIds.length === 0) return result;
  const rows = await prisma.$queryRaw<Array<{
    id: bigint;
    feedbackId: bigint;
    originalName: string;
    mimeType: string;
    sizeBytes: number;
    createdAt: Date;
  }>>(
    Prisma.sql`SELECT id, feedbackId, originalName, mimeType, sizeBytes, createdAt
               FROM FeedbackAttachment
               WHERE feedbackId IN (${Prisma.join(feedbackIds)})
               ORDER BY id ASC`
  ).catch(() => []);
  for (const row of rows) {
    const key = String(row.feedbackId);
    const list = result.get(key) || [];
    list.push(serializeAttachment(row));
    result.set(key, list);
  }
  return result;
}
