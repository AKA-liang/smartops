import { randomUUID } from "crypto";
import { promises as fs } from "fs";
import path from "path";

export type FeedbackAttachmentDto = {
  id: string;
  feedbackId: string;
  originalName: string;
  mimeType: string;
  sizeBytes: number;
  url: string;
  createdAt: Date;
};

export const FEEDBACK_MAX_FILES = 4;
export const FEEDBACK_MAX_FILE_SIZE = 5 * 1024 * 1024;
export const FEEDBACK_ALLOWED_MIME = new Set(["image/png", "image/jpeg", "image/webp", "image/gif"]);

export function getFeedbackUploadRoot() {
  return process.env.FEEDBACK_UPLOAD_DIR || path.join(process.cwd(), "uploads", "feedback");
}

export function serializeAttachment(row: {
  id: bigint | number | string;
  feedbackId: bigint | number | string;
  originalName: string;
  mimeType: string;
  sizeBytes: number;
  createdAt: Date;
}): FeedbackAttachmentDto {
  const id = String(row.id);
  return {
    id,
    feedbackId: String(row.feedbackId),
    originalName: row.originalName,
    mimeType: row.mimeType,
    sizeBytes: Number(row.sizeBytes),
    url: `/api/feedback/attachments/${id}`,
    createdAt: row.createdAt,
  };
}

export async function saveFeedbackFile(file: File) {
  if (!FEEDBACK_ALLOWED_MIME.has(file.type)) {
    throw new Error("仅支持 PNG、JPG、WebP 或 GIF 图片");
  }
  if (file.size > FEEDBACK_MAX_FILE_SIZE) {
    throw new Error("单张图片不能超过 5MB");
  }

  const today = new Date();
  const relativeDir = path.join(String(today.getFullYear()), String(today.getMonth() + 1).padStart(2, "0"));
  const uploadDir = path.join(getFeedbackUploadRoot(), relativeDir);
  await fs.mkdir(uploadDir, { recursive: true });

  const ext = path.extname(file.name || "").slice(0, 12) || mimeToExt(file.type);
  const fileName = `${Date.now()}-${randomUUID()}${ext}`;
  const storagePath = path.join(relativeDir, fileName);
  const fullPath = path.join(getFeedbackUploadRoot(), storagePath);

  const bytes = Buffer.from(await file.arrayBuffer());
  await fs.writeFile(fullPath, bytes);

  return {
    originalName: file.name || fileName,
    mimeType: file.type,
    sizeBytes: file.size,
    storagePath,
  };
}

export async function readFeedbackFile(storagePath: string) {
  const root = path.resolve(getFeedbackUploadRoot());
  const fullPath = path.resolve(root, storagePath);
  if (!fullPath.startsWith(root)) throw new Error("Invalid attachment path");
  return fs.readFile(fullPath);
}

export async function deleteFeedbackFile(storagePath: string) {
  try {
    const root = path.resolve(getFeedbackUploadRoot());
    const fullPath = path.resolve(root, storagePath);
    if (!fullPath.startsWith(root)) return;
    await fs.unlink(fullPath);
  } catch {
    // Best effort cleanup.
  }
}

function mimeToExt(mime: string) {
  if (mime === "image/png") return ".png";
  if (mime === "image/jpeg") return ".jpg";
  if (mime === "image/webp") return ".webp";
  if (mime === "image/gif") return ".gif";
  return "";
}
