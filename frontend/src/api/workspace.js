const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "").replace(
  /\/$/,
  "",
);
const API_URL = `${API_BASE_URL}/api/v1`;
const REQUEST_TIMEOUT_MS = 70_000;

export class ApiError extends Error {
  constructor(message, status = null, code = "request_failed") {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

async function request(path, { token, body, headers, ...options } = {}) {
  const controller = new AbortController();
  const timeoutId = window.setTimeout(
    () => controller.abort(),
    REQUEST_TIMEOUT_MS,
  );

  try {
    const response = await fetch(`${API_URL}${path}`, {
      ...options,
      headers: {
        ...(body instanceof FormData ? {} : { "Content-Type": "application/json" }),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...headers,
      },
      body:
        body instanceof FormData || typeof body === "string"
          ? body
          : body === undefined
            ? undefined
            : JSON.stringify(body),
      signal: controller.signal,
    });
    const payload = await response.json().catch(() => null);

    if (!response.ok) {
      const message =
        payload?.error?.message ??
        (typeof payload?.detail === "string" ? payload.detail : null) ??
        `请求失败（HTTP ${response.status}）。`;
      throw new ApiError(
        message,
        response.status,
        payload?.error?.code ?? "request_failed",
      );
    }

    return payload;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiError("请求超时，请稍后重试。", null, "request_timeout");
    }
    throw new ApiError(
      "无法连接 Backend，请确认 FastAPI 已启动。",
      null,
      "network_error",
    );
  } finally {
    window.clearTimeout(timeoutId);
  }
}

export function registerUser(credentials) {
  return request("/auth/register", {
    method: "POST",
    body: credentials,
  });
}

export function loginUser(credentials) {
  return request("/auth/login", {
    method: "POST",
    body: credentials,
  });
}

export function listFiles(token) {
  return request("/files", { token });
}

export function uploadFile(token, file) {
  const body = new FormData();
  body.append("file", file);
  return request("/files", {
    token,
    method: "POST",
    body,
  });
}

export function chunkFile(token, fileId) {
  return request(`/files/${fileId}/chunks`, {
    token,
    method: "POST",
  });
}

export function embedFile(token, fileId) {
  return request(`/files/${fileId}/embeddings`, {
    token,
    method: "POST",
  });
}

export function askRag(token, query, conversationId = null) {
  return request("/rag/ask", {
    token,
    method: "POST",
    body: {
      query,
      top_k: 5,
      conversation_id: conversationId,
    },
  });
}

export function listConversations(token) {
  return request("/conversations", { token });
}

export function loadConversation(token, conversationId) {
  return request(`/conversations/${conversationId}`, { token });
}

export function askFileTool(token) {
  return request("/tools/ask", {
    token,
    method: "POST",
    body: {
      message: "请使用工具列出我当前上传的文件，并简要总结数量。",
    },
  });
}
