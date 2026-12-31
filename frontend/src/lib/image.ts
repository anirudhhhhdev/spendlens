/** Phone photos are 3-8 MB; the server needs far less. Smaller uploads are faster and use less mobile data (B5). */
const LONG_SIDE = 2000;
const SHORT_SIDE = 1000; // a long narrow bill keeps enough pixels per letter

export function targetScale(width: number, height: number): number {
  const long = Math.max(width, height), short = Math.min(width, height);
  return Math.min(1, Math.max(LONG_SIDE / long, SHORT_SIDE / short));
}

/** The photo at most ~2000 px, or the original if the browser can't do it or it wouldn't be smaller. */
export async function shrinkPhoto(file: File): Promise<File> {
  if (!file.type.startsWith("image/") || typeof createImageBitmap !== "function") return file;
  try {
    const bmp = await createImageBitmap(file, { imageOrientation: "from-image" });
    const scale = targetScale(bmp.width, bmp.height);
    if (scale === 1) { bmp.close(); return file; }
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bmp.width * scale);
    canvas.height = Math.round(bmp.height * scale);
    const ctx = canvas.getContext("2d");
    if (!ctx) return file;
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(bmp, 0, 0, canvas.width, canvas.height);
    bmp.close();
    const blob = await new Promise<Blob | null>((r) => canvas.toBlob(r, "image/jpeg", 0.9));
    return blob && blob.size < file.size ? new File([blob], "receipt.jpg", { type: "image/jpeg" }) : file;
  } catch {
    return file;
  }
}
