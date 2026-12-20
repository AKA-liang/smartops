import { NextRequest, NextResponse } from "next/server";
import { Prisma } from "@prisma/client";
import { prisma } from "@/lib/prisma";
import {
  FEEDBACK_MAX_FILES,
  saveFeedbackFile,
  serializeAttachment,
} from "@/lib/feedback-attachments";

type Attachment = ReturnType<typeof serializeAttachment>;

function getUserId(req: NextRequest): bigint | null {
  const id = req.headers.get("x-user-id");
  return id ? BigInt(id) : null;
}

export async function GET(req: NextRequest) {
  const userId = getUserId(req);
  if (!userId) return NextResponse.json({ error: "Unauthorized" }, { status: 401 });

  const feedbacks = await prisma.feedback.findMany({
    where: { userId },
    orderBy: { createdAt: "desc" },
  });
  const attachmentMap = await loadAttachmentMap(feedbacks.map((f) => f.id));
  return NextResponse.json(feedbacks.map((f) => serializeFeedback(f, attachmentMap.get(String(f.id)) || [])));
}

export async function POST(req: NextRequest) {
  const userId = getUserId(req);
  if (!userId) return NextResponse.json({ error: "Unauthorized" }, { status: 401 });

  const parsed = await parseFeedbackRequest(req);
  if (!parsed.content.trim()) return NextResponse.json({ error: "反馈内容不能为空" }, { status: 400 });
  if (parsed.files.length > FEEDBACK_MAX_FILES) {
    return NextResponse.json({ error: `最多上传 ${FEEDBACK_MAX_FILES} 张图片` }, { status: 400 });
  }

  try {
    const savedFiles = [];
    for (const file of parsed.files) savedFiles.push(await saveFeedbackFile(file));

    const fb = await prisma.feedback.create({ data: { userId, content: parsed.content.trim() } });
    for (const file of savedFiles) {
      await prisma.$executeRaw`
        INSERT INTO FeedbackAttachment (feedbackId, originalName, mimeType, sizeBytes, storagePath)
        VALUES (${fb.id}, ${file.originalName}, ${file.mimeType}, ${file.sizeBytes}, ${file.storagePath})
      `;
    }

    const attachmentMap = await loadAttachmentMap([fb.id]);
    return NextResponse.json(serializeFeedback(fb, attachmentMap.get(String(fb.id)) || []));
  } catch (e) {
    const message = e instanceof Error ? e.message : "提交失败";
    return NextResponse.json({ error: message }, { status: 400 });
  }
}

async function parseFeedbackRequest(req: NextRequest): Promise<{ content: string; files: File[] }> {
  const contentType = req.headers.get("content-type") || "";
  if (contentType.includes("multipart/form-data")) {
    const form = await req.formData();
    const content = String(form.get("content") || "");
    const files = form
      .getAll("images")
      .filter((item): item is File => typeof item !== "string" && item.size > 0);
    return { content, files };
  }

  const body = await req.json().catch(() => ({}));
  return { content: String(body.content || ""), files: [] };
}

function serializeFeedback(
  feedback: {
    id: bigint;
    userId: bigint;
    content: string;
    status: string;
    adminReply: string | null;
    createdAt: Date;
    updatedAt: Date;
  },
  attachments: Attachment[],
) {
  return {
    ...feedback,
    id: String(feedback.id),
    userId: String(feedback.userId),
    attachments,
  };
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
