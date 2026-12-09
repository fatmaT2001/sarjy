import { createClient } from "@/lib/supabase/client";

export type Message = { id: string; role: "user" | "assistant"; content: string; created_at: string };
export type Conversation = { id: string; title: string; created_at: string; updated_at: string };

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const { data } = await createClient().auth.getSession();
  const response = await fetch(`${process.env.NEXT_PUBLIC_API_URL ?? ""}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${data.session?.access_token ?? ""}`,
      ...init.headers,
    },
  });
  if (!response.ok) throw new Error(`${init.method ?? "GET"} ${path} failed: ${response.status}`);
  return response.status === 204 ? (undefined as T) : response.json();
}
