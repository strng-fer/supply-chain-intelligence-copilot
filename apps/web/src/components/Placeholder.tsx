import { Card, EmptyState, PageHeader } from "@/components/ui/basics";

export function Placeholder({ title }: { title: string }) {
  return (
    <>
      <PageHeader title={title} />
      <Card>
        <EmptyState title="Halaman ini sedang dibangun." />
      </Card>
    </>
  );
}
