const API_BASE = import.meta.env.VITE_API_URL ?? "/api";

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

async function parseResponse<T>(response: Response): Promise<T> {
  if (response.status === 204) return undefined as T;
  const contentType = response.headers.get("content-type") ?? "";
  if (!contentType.toLowerCase().includes("application/json")) {
    const hint = response.status >= 500
      ? "Check the backend logs and run `python manage.py migrate`."
      : "Check the API URL and frontend proxy configuration.";
    throw new ApiError(
      `The API returned ${contentType || "a non-JSON response"} (HTTP ${response.status}). ${hint}`,
      response.status,
    );
  }

  const body = await response.json();
  if (!response.ok) {
    const message = body.detail ?? JSON.stringify(body);
    throw new ApiError(message || `Request failed with HTTP ${response.status}.`, response.status);
  }
  return body as T;
}

function apiUrl(path: string) {
  const [resource, query] = path.split("?", 2);
  const normalized = resource.replace(/^\/+|\/+$/g, "");
  return `${API_BASE}/${normalized}/${query ? `?${query}` : ""}`;
}

export async function apiRequest<T>(
  path: string,
  token: string,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  if (typeof FormData !== "undefined" && init.body instanceof FormData) {
    headers.delete("Content-Type");
  } else {
    headers.set("Content-Type", "application/json");
  }
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const response = await fetch(apiUrl(path), {
    ...init,
    headers,
  });
  try {
    return await parseResponse<T>(response);
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      window.dispatchEvent(new Event("omni:unauthorized"));
    }
    throw error;
  }
}

export async function apiRequestAll<T extends { id: number }>(
  path: string,
  token: string,
): Promise<T[]> {
  const allRows: T[] = [];
  let page = 1;

  while (true) {
    const separator = path.includes("?") ? "&" : "?";
    const response = await apiRequest<T[] | { results?: T[]; next?: string | null }>(
      `${path}${separator}page=${page}`,
      token,
    );
    if (Array.isArray(response)) return response;
    allRows.push(...(response.results ?? []));
    if (!response.next) return allRows;
    page += 1;
  }
}

export async function signIn(username: string, password: string): Promise<{ access: string }> {
  const response = await fetch(`${API_BASE}/auth/token/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
  return parseResponse<{ access: string }>(response);
}

export async function downloadAdmissionDocument(id: number, kind: string, token: string) {
  const response = await fetch(apiUrl(`admissions/${id}/document?kind=${encodeURIComponent(kind)}`), {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!response.ok) {
    if (response.status === 401) window.dispatchEvent(new Event("omni:unauthorized"));
    await parseResponse<never>(response);
    throw new ApiError(`Download failed with HTTP ${response.status}.`, response.status);
  }
  const blobUrl = URL.createObjectURL(await response.blob());
  const filename = response.headers.get("content-disposition")?.match(/filename="([^"]+)"/)?.[1] ?? kind;
  const link = document.createElement("a");
  link.href = blobUrl;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);
}
