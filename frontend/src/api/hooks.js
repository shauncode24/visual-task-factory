import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, qs } from "./client";

export const ACTIVE = ["queued", "running"];

export const useRuns = () =>
  useQuery({ queryKey: ["runs"], queryFn: () => api("/api/eval-runs"), refetchInterval: 5000 });
export const useOptions = () =>
  useQuery({ queryKey: ["options"], queryFn: () => api("/api/pipeline/options") });
export const useModels = () =>
  useQuery({ queryKey: ["models"], queryFn: () => api("/api/models") });
export const useEstimate = (s) =>
  useQuery({
    queryKey: ["estimate", s], enabled: !!s, retry: false,
    queryFn: () => api("/api/pipeline/estimate", { method: "POST", body: JSON.stringify(s) }),
  });
export const useRunDetail = (id) =>
  useQuery({
    queryKey: ["run", id],
    queryFn: () => api(`/api/eval-runs/${id}`),
    refetchInterval: (q) => (ACTIVE.includes(q.state.data?.run.status ?? "") ? 3000 : false),
  });
export const useLog = (id, enabled) =>
  useQuery({
    queryKey: ["log", id], enabled, refetchInterval: enabled ? 4000 : false,
    queryFn: () => api(`/api/eval-runs/${id}/log`),
  });
export const useSummary = (run) =>
  useQuery({ queryKey: ["summary", run], queryFn: () => api(`/api/results/summary${qs({ run })}`) });
export const useBreakpoints = (run) =>
  useQuery({ queryKey: ["bp", run], queryFn: () => api(`/api/experiments/breakpoints${qs({ run })}`) });
export const useExplore = (params) =>
  useQuery({
    queryKey: ["explore", params], placeholderData: (prev) => prev,
    queryFn: () => api(`/api/explore${qs(params)}`),
  });
export const useItem = (id, run) =>
  useQuery({ queryKey: ["item", id, run], queryFn: () => api(`/api/items/${id}${qs({ run })}`) });
export const useCompare = (a, b) =>
  useQuery({
    queryKey: ["compare", a, b], enabled: !!a && !!b,
    queryFn: () => api(`/api/eval-runs/compare${qs({ a, b })}`),
  });

export function useStartRun() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (s) => api("/api/eval-runs", { method: "POST", body: JSON.stringify(s) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["runs"] }),
  });
}
export function useRunAction(id) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (action) => api(`/api/eval-runs/${id}/${action}`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries(),
  });
}
export function useDecide() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (b) => api("/api/audit", { method: "POST", body: JSON.stringify(b) }),
    onSuccess: () => qc.invalidateQueries(),
  });
}