import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, qs } from "./client";

export const ACTIVE = ["queued", "running"];
const read = (key, path, extra = {}) => useQuery({ queryKey: key, queryFn: () => api(path), ...extra });

export const useRuns = () => read(["runs"], "/api/eval-runs", { refetchInterval: 5000 });
export const useOptions = () => read(["options"], "/api/pipeline/options");
export const useModels = () => read(["models"], "/api/models");
export const useEstimate = (s) =>
  useQuery({
    queryKey: ["estimate", s], enabled: !!s, retry: false, placeholderData: keepPreviousData,
    queryFn: () => api("/api/pipeline/estimate", { method: "POST", body: JSON.stringify(s) }),
  });
export const useRunDetail = (id) =>
  useQuery({
    queryKey: ["run", id], queryFn: () => api(`/api/eval-runs/${id}`),
    refetchInterval: (q) => (ACTIVE.includes(q.state.data?.run.status ?? "") ? 3000 : false),
  });
export const useRunGrid = (id) =>
  useQuery({ queryKey: ["grid", id], queryFn: () => api(`/api/eval-runs/${id}/grid`), refetchInterval: 3000, retry: false });
export const useLog = (id, enabled) =>
  useQuery({
    queryKey: ["log", id], enabled, refetchInterval: enabled ? 4000 : false,
    queryFn: () => api(`/api/eval-runs/${id}/log`),
  });
export const useSummary = (run) => read(["summary", run], `/api/results/summary${qs({ run })}`);
export const useAccuracy = (run, group_by) => read(["acc", run, group_by], `/api/results/accuracy${qs({ run, group_by })}`);
export const useDecomposition = (run) => read(["decomp", run], `/api/experiments/decomposition${qs({ run })}`);
export const useFactors = (run) => read(["factors", run], `/api/experiments/factor-effects${qs({ run })}`);
export const useBreakpoints = (run) => read(["bp", run], `/api/experiments/breakpoints${qs({ run })}`);
export const useReliability = (run) => read(["reliability", run], `/api/results/reliability${qs({ run })}`);
export const useControls = (run) => read(["controls", run], `/api/experiments/controls${qs({ run })}`);
export const useOverview = (run) => read(["overview", run], `/api/overview${qs({ run })}`, { staleTime: 30000 });
export const useAudit = (run) => read(["audit", run], `/api/audit${qs({ run })}`);
export const useExplore = (params) =>
  useQuery({ queryKey: ["explore", params], placeholderData: keepPreviousData, queryFn: () => api(`/api/explore${qs(params)}`) });
export const useItem = (id, run) => read(["item", id, run], `/api/items/${id}${qs({ run })}`);
export const useCompare = (a, b) =>
  read(["compare", a, b], `/api/eval-runs/compare${qs({ a, b })}`, { enabled: !!a && !!b });

export function useModelLabels() {
  const q = useModels();
  const map = Object.fromEntries((q.data ?? []).map((m) => [m.id, m.label]));
  return (id) => map[id] ?? (id.split("/").slice(1).join("/") || id);
}

export function useStartHardSet() {
  return useMutation({ mutationFn: (b) => api("/api/harden", { method: "POST", body: JSON.stringify(b) }) });
}
export const useHardSet = (id) =>
  useQuery({
    queryKey: ["hard-set", id], enabled: !!id,
    queryFn: () => api(`/api/harden/${id}`),
    refetchInterval: (q) => (q.state.data?.status === "running" ? 2000 : false),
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