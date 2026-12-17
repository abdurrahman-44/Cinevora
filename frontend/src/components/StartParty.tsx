"use client";

import { useMutation } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { accountRequest, jsonRequest } from "@/lib/account";

export function StartParty({ movieId, profileId }: { movieId: string; profileId: string }) {
  const router = useRouter();
  const start = useMutation({
    mutationFn: () => accountRequest<{ code: string }>("/parties", jsonRequest("POST", {
      movie_id: movieId, profile_id: profileId,
    })),
    onSuccess: ({ code }) => router.push(`/party/${code}`),
  });
  return <>
    <button type="button" className="library-action" disabled={start.isPending} onClick={() => start.mutate()}>
      {start.isPending ? "Creating room…" : "Start watch party"}
    </button>
    {start.isError && <p role="alert">{start.error.message}</p>}
  </>;
}
