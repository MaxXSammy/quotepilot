import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
  type QueryClient,
} from "@tanstack/react-query";
import {
  api,
  ApiError,
  type Correction,
  type Decision,
  type DraftInput,
  type QualityRating,
  type Review,
  type Session,
  type SettingsUpdate,
  type StepInput,
  type TenderCreate,
  type Weights,
} from "./client";

const SESSION = ["session"] as const;

export const useConfig = () => useQuery({ queryKey: ["config"], queryFn: api.config });
export const useSession = () => useQuery({ queryKey: SESSION, queryFn: api.session });
export const useUsers = () => useQuery({ queryKey: ["users"], queryFn: api.users });
export const useTenders = () => useQuery({ queryKey: ["tenders"], queryFn: api.tenders });
export const useTender = (id: number) =>
  useQuery({ queryKey: ["tender", id], queryFn: () => api.tender(id) });
export const useComparison = (id: number) =>
  useQuery({ queryKey: ["comparison", id], queryFn: () => api.comparison(id) });
/** The ranking with other weights. Calculated by the backend, stored nowhere. */
export const useWeightPreview = (id: number, weights: Weights | null) =>
  useQuery({
    queryKey: ["comparison", id, "preview", weights],
    queryFn: () => api.comparison(id, weights!),
    enabled: weights !== null,
    placeholderData: keepPreviousData,
  });

export function useCreateTender(csrfToken: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: TenderCreate) => api.createTender(body, csrfToken),
    onSuccess: async (tender) => {
      client.setQueryData(["tender", tender.id], tender);
      await client.invalidateQueries({ queryKey: ["tenders"] });
    },
  });
}

/** Whatever is derived from a tender has to be fetched again after a change. */
function forget(client: QueryClient, tender: number) {
  for (const key of ["decision", "emails", "log"]) {
    client.removeQueries({ queryKey: [key, tender] });
  }
}

export function useUpdateSettings(id: number, csrfToken: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: SettingsUpdate) => api.updateSettings(id, body, csrfToken),
    onSuccess: async (tender) => {
      client.setQueryData(["tender", id], tender);
      // Settings change every result.
      client.removeQueries({ queryKey: ["comparison", id] });
      forget(client, id);
      await client.invalidateQueries({ queryKey: ["tenders"] });
    },
  });
}

export const useReview = (tender: number, quote: number) =>
  useQuery({ queryKey: ["review", tender, quote], queryFn: () => api.review(tender, quote) });

/** Quotes and their values change the tender, every result and the overview. */
function useTenderChanged(tender: number) {
  const client = useQueryClient();
  return async () => {
    client.removeQueries({ queryKey: ["comparison", tender] });
    forget(client, tender);
    await Promise.all([
      client.invalidateQueries({ queryKey: ["tender", tender] }),
      client.invalidateQueries({ queryKey: ["tenders"] }),
    ]);
  };
}

export type ReviewChange =
  | { kind: "value"; body: Correction }
  | { kind: "quality"; body: QualityRating };

export function useReviewChange(tender: number, quote: number, csrfToken: string) {
  const client = useQueryClient();
  const changed = useTenderChanged(tender);
  return useMutation({
    mutationFn: (change: ReviewChange): Promise<Review> =>
      change.kind === "value"
        ? api.correct(tender, quote, change.body, csrfToken)
        : api.rateQuality(tender, quote, change.body, csrfToken),
    onSuccess: async (review) => {
      // The other quotes of this tender now carry an outdated version.
      client.removeQueries({ queryKey: ["review", tender], type: "inactive" });
      client.setQueryData(["review", tender, quote], review);
      await changed();
    },
  });
}

export function useLoadSampleQuote(tender: number, csrfToken: string) {
  const changed = useTenderChanged(tender);
  return useMutation({
    mutationFn: () => api.loadSampleQuote(tender, csrfToken),
    onSuccess: changed,
  });
}

export function useUploadQuote(tender: number, csrfToken: string) {
  const changed = useTenderChanged(tender);
  return useMutation({
    mutationFn: ({ supplier, file }: { supplier: string; file: File }) =>
      api.uploadQuote(tender, supplier, file, csrfToken),
    onSuccess: changed,
  });
}

export const useDecision = (tender: number) =>
  useQuery({ queryKey: ["decision", tender], queryFn: () => api.decision(tender) });
export const useEmails = (tender: number) =>
  useQuery({ queryKey: ["emails", tender], queryFn: () => api.emails(tender) });
export const useLog = (tender: number) =>
  useQuery({ queryKey: ["log", tender], queryFn: () => api.log(tender) });

export type DecisionChange = { kind: "save"; body: DraftInput } | { kind: "step"; body: StepInput };

export function useDecisionChange(tender: number, csrfToken: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (change: DecisionChange): Promise<Decision> =>
      change.kind === "save"
        ? api.saveDraft(tender, change.body, csrfToken)
        : api.step(tender, change.body, csrfToken),
    onSuccess: async (decision) => {
      client.setQueryData(["decision", tender], decision);
      // Locks, mails and the log all follow from the decision.
      client.removeQueries({ queryKey: ["emails", tender] });
      client.removeQueries({ queryKey: ["log", tender] });
      client.removeQueries({ queryKey: ["review", tender] });
      await Promise.all([
        client.invalidateQueries({ queryKey: ["tender", tender] }),
        client.invalidateQueries({ queryKey: ["tenders"] }),
      ]);
    },
  });
}

/** Forget everything the previous user could see. */
function useReplaceSession() {
  const client = useQueryClient();
  return (session: Session | null) => {
    client.removeQueries({
      predicate: (query) => !["config", "session"].includes(String(query.queryKey[0])),
    });
    client.setQueryData(SESSION, session);
  };
}

export function useLogin() {
  const replace = useReplaceSession();
  return useMutation({
    mutationFn: ({ email, password }: { email: string; password: string }) =>
      api.login(email, password),
    onSuccess: replace,
  });
}

export function useDemoLogin() {
  const replace = useReplaceSession();
  return useMutation({ mutationFn: api.demoLogin, onSuccess: replace });
}

export function useLogout() {
  const replace = useReplaceSession();
  return useMutation({
    mutationFn: async (csrfToken: string) => {
      try {
        await api.logout(csrfToken);
      } catch (error) {
        // Already logged out on the server.
        if (!(error instanceof ApiError && error.status === 401)) throw error;
      }
    },
    onSuccess: () => replace(null),
  });
}
