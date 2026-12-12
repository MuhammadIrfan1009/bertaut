import { StudioEditor } from "@/features/studio/studio-editor";

export default async function StudioEditorPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <StudioEditor documentId={id} />;
}
