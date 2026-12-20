import { NextRequest, NextResponse } from "next/server";
import { prisma } from "@/lib/prisma";
import { deleteFeedbackFile } from "@/lib/feedback-attachments";

export async function PUT(req: NextRequest, { params }: { params: { id: string } }) {
  const data = await req.json();
  const updateData: Record<string, unknown> = {};
  if (data.status) updateData.status = data.status;
  if (data.adminReply !== undefined) updateData.adminReply = data.adminReply;

  const fb = await prisma.feedback.update({ where: { id: BigInt(params.id) }, data: updateData });
  return NextResponse.json({ ...fb, id: String(fb.id), userId: String(fb.userId) });
}

export async function DELETE(_req: NextRequest, { params }: { params: { id: string } }) {
  const feedbackId = BigInt(params.id);
  const attachments = await prisma.$queryRaw<Array<{ storagePath: string }>>`
    SELECT storagePath FROM FeedbackAttachment WHERE feedbackId = ${feedbackId}
  `;

  await prisma.feedback.delete({ where: { id: feedbackId } });
  await Promise.all(attachments.map((item) => deleteFeedbackFile(item.storagePath)));

  return NextResponse.json({ ok: true });
}
