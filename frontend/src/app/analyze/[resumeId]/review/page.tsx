import { ReviewWorkspace } from "@/features/analyze/review-workspace";

export default async function ReviewResumePage({
  params,
}: {
  params: Promise<{ resumeId: string }>;
}) {
  const { resumeId } = await params;
  return <ReviewWorkspace resumeId={resumeId} />;
}
