/** One of: right, wrong, unreadable, failed, waiting. */
export function outcomeOf(a) {
  if (!a) return "waiting";
  if (a.status === "api_error") return "failed";
  if (a.status === "unparseable" || a.status === "refused") return "unreadable";
  return a.correct ? "right" : "wrong";
}