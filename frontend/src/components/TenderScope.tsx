import type { ReactNode } from "react";
import { useSearchParams } from "react-router";
import type { Session, TenderSummary } from "../api/client";
import { useTenders } from "../api/queries";
import { NewTenderLink } from "./NewTenderLink";
import { NextStep } from "./NextStep";
import { Empty, ErrorState, Loading } from "./states";
import { Card, PageHeader } from "./ui";

interface Props<T> {
  session: Session;
  title: string;
  children: (value: T) => ReactNode;
}

function Loaded({ session, title, children }: Props<TenderSummary[]>) {
  const tenders = useTenders();
  if (tenders.data?.length) return <>{children(tenders.data)}</>;
  return (
    <>
      <PageHeader title={title} />
      <Card>
        {tenders.isPending && <Loading />}
        {tenders.isError && (
          <ErrorState message={tenders.error.message} onRetry={() => void tenders.refetch()} />
        )}
        {tenders.data && (
          <>
            <Empty>Es gibt noch keine Ausschreibung. Beispieldaten lädt der Demo-Modus.</Empty>
            <NewTenderLink session={session} />
          </>
        )}
      </Card>
    </>
  );
}

/**
 * Loading, error and empty states shared by the views that work on tenders.
 * The role check only chooses what to show; the backend enforces the rights.
 */
export function TenderList({ session, title, children }: Props<TenderSummary[]>) {
  if (!session.user.roles.some((role) => role === "buyer" || role === "approver")) {
    return (
      <>
        <PageHeader title={title} />
        <Card>
          <Empty>Ausschreibungen sehen nur Einkäufer und Freigeber.</Empty>
        </Card>
      </>
    );
  }
  return (
    <Loaded session={session} title={title}>
      {children}
    </Loaded>
  );
}

/** The tender named in the address (?ausschreibung=2), otherwise the first one. */
export function CurrentTender({ session, title, children }: Props<number>) {
  const [params] = useSearchParams();
  const wanted = Number(params.get("ausschreibung"));
  return (
    <TenderList session={session} title={title}>
      {(tenders) => {
        const tender = tenders.find((entry) => entry.id === wanted) ?? tenders[0]!;
        return (
          <div key={tender.id}>
            <NextStep session={session} tender={tender} />
            {children(tender.id)}
          </div>
        );
      }}
    </TenderList>
  );
}
