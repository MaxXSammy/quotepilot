import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError, type Session } from "./client";

const SESSION = ["session"] as const;

export const useConfig = () => useQuery({ queryKey: ["config"], queryFn: api.config });
export const useSession = () => useQuery({ queryKey: SESSION, queryFn: api.session });
export const useUsers = () => useQuery({ queryKey: ["users"], queryFn: api.users });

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
