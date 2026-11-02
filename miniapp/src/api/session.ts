import { request, saveToken } from "./http";
import type { Role } from "./types";

export { loadToken, saveToken } from "./http";

export function auth(initData: string) {
  return request<{ token: string; role: Role; telegram_id: number; endpoint_host?: string }>("/api/auth/telegram", {
    method: "POST",
    body: JSON.stringify({ init_data: initData }),
  }).then((result) => {
    saveToken(result.token);
    return result;
  });
}
