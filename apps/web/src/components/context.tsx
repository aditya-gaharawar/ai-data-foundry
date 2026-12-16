"use client";
import { createContext, useContext, useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { ApiCall, Organization, Project, SessionInfo } from "@/lib/api";

type AuthContext = {
  call: ApiCall;
  organization: Organization;
  project: string;
  projects: Project[];
  session: SessionInfo;
  toast: (value: string) => void;
};
export const WorkspaceContext = createContext<AuthContext | null>(null);
export function useWorkspace() {
  const value = useContext(WorkspaceContext);
  if (!value) throw new Error("Workspace provider is missing.");
  return value;
}
export function useResource<T>(
  path: string,
  poll: boolean | ((data: T | undefined) => boolean) = false,
  enabled = true,
) {
  const { call, organization } = useWorkspace();
  return useQuery({
    queryKey: [organization.id, path],
    queryFn: ({ signal }) => call<T>(path, { signal }),
    enabled,
    refetchInterval: (query) => {
      const active = typeof poll === "function" ? poll(query.state.data) : poll;
      return active ? 2000 : false;
    },
  });
}

export function useDebouncedSearch(value: string) {
  const [term, setTerm] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setTerm(value), 200);
    return () => clearTimeout(timer);
  }, [value]);
  return term;
}
