import type { UseQueryResult } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { ErrorState, Loading } from "./states";
import { Card, PageHeader } from "./ui";

/** Loading and error state of a view that waits for one request. */
export function Pending({ title, query }: { title: string; query: UseQueryResult }) {
  let content: ReactNode = <Loading />;
  if (query.isError) {
    content = <ErrorState message={query.error.message} onRetry={() => void query.refetch()} />;
  }
  return (
    <>
      <PageHeader title={title} />
      <Card>{content}</Card>
    </>
  );
}
