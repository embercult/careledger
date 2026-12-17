import { useQuery } from "@tanstack/react-query";
import { api, unwrap } from "../api/client";

export function ReviewPage() {
  const next = useQuery({ queryKey: ["review", "next"], queryFn: async () => unwrap(await api.GET("/api/review/next")) });
  return <h1>{next.isLoading ? "Loading" : "Review"}</h1>;
}
