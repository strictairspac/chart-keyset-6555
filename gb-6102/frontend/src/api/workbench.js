import { request } from "./http.js";

export const api = {
  config: () => request("/workbench"),
  login: data => request("/auth/login", {method: "POST", data}),
  cases: () => request("/cases"),
  createCase: data => request("/cases", {method: "POST", data}),
  runs: () => request("/runs"),
  run: (id, signal) => request(`/runs/${id}`, {signal}),
  enqueue: (id, data) => request(`/cases/${id}/runs`, {method: "POST", data}),
  review: id => request(`/runs/${id}/review`),
  submitReview: (id, data) => request(`/runs/${id}/review`, {method: "POST", data}),
  export: id => request(`/runs/${id}/export`, {raw: true}),
  audit: () => request("/audit", {signal: AbortSignal.timeout(5000)}),
  backfill: (id, data) => request(`/cases/${id}/backfill`, {method: "POST", data}),
  acceptance: (id, cursor, size) => {
    const params = new URLSearchParams({size: String(size)});
    if (cursor) { params.set("cursor_date", cursor.issue_date); params.set("cursor_seq", String(cursor.seq)); }
    return request(`/cases/${id}/acceptance?${params}`);
  },
};
