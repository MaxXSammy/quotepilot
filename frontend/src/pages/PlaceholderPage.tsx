import { Empty } from "../components/states";
import { Card, PageHeader } from "../components/ui";

export function PlaceholderPage({ title, stage }: { title: string; stage: number }) {
  return (
    <>
      <PageHeader title={title} />
      <Card>
        <Empty>{`Diese Ansicht entsteht in Etappe ${stage}.`}</Empty>
      </Card>
    </>
  );
}
